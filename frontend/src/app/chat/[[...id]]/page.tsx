"use client";

import { Suspense, useEffect, useRef, useState } from "react";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  BookOpen,
  Calendar,
  Check,
  ChevronDown,
  ClipboardCheck,
  Copy,
  Database,
  ExternalLink,
  Eye,
  FileCheck,
  FileText,
  FolderOpen,
  GraduationCap,
  Info,
  Languages,
  Mic,
  MicOff,
  Paperclip,
  Pause,
  Play,
  RotateCcw,
  RotateCw,
  Send,
  Square,
  Volume2,
  X,
} from "lucide-react";
import { MaharashtraEmblem } from "@/components/ui/MaharashtraEmblem";
import {
  AssociatedDocument,
  Citation,
  DocumentItem,
  apiFetch,
  fetchConversation,
  fetchDocuments,
  uploadDocument,
} from "@/lib/api";
import { useLanguage } from "@/context/LanguageContext";
import { SupportedLanguage } from "@/lib/constants";
import { useVoice } from "@/hooks/useVoice";

const SPEED_OPTIONS = [0.75, 1.0, 1.25, 1.5];

interface MessageItem {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations?: Citation[];
  related_questions?: string[];
  language?: string;
  attachedDocName?: string;
  isStreaming?: boolean;
}

interface AttachedFileInfo {
  file: File;
  name: string;
  sizeKb: number;
  docId?: string;
  status: "ready" | "uploading" | "indexed" | "error";
  errorMessage?: string;
}

function ChatContent() {
  const params = useParams();
  const searchParams = useSearchParams();
  const router = useRouter();
  const { language, t } = useLanguage();

  const conversationId = params?.id
    ? Array.isArray(params.id)
      ? params.id[0]
      : params.id
    : null;
  const initialQuery = searchParams.get("q") || "";
  const preselectedDocParam = searchParams.get("doc") || "";

  const [messages, setMessages] = useState<MessageItem[]>([]);
  const [input, setInput] = useState("");
  const [activeConvId, setActiveConvId] = useState<string | null>(conversationId);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [activeSpeakingMsgId, setActiveSpeakingMsgId] = useState<string | null>(null);
  const [isGenerating, setIsGenerating] = useState(false);

  // Centralized Document Library & Scoping State
  const [libraryDocs, setLibraryDocs] = useState<DocumentItem[]>([]);
  const [searchScope, setSearchScope] = useState<"all" | "selected">(
    preselectedDocParam ? "selected" : "all"
  );
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>(
    preselectedDocParam ? [preselectedDocParam] : []
  );
  const [isDocDropdownOpen, setIsDocDropdownOpen] = useState(false);

  // Conversation-associated documents restored from DB
  const [associatedDocs, setAssociatedDocs] = useState<AssociatedDocument[]>([]);

  // Temporary Attachment state (stays in composer until user submits question)
  const [attachedFile, setAttachedFile] = useState<AttachedFileInfo | null>(null);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const docMenuRef = useRef<HTMLDivElement>(null);
  const abortControllerRef = useRef<AbortController | null>(null);

  const {
    isRecording,
    startRecording,
    stopRecording,
    speak,
    pauseSpeech,
    resumeSpeech,
    stopSpeech,
    replaySpeech,
    playbackRate,
    setPlaybackRate,
    progress: speechProgress,
    isPlaying,
    isPaused,
    voiceStatus,
    errorMessage: voiceError,
  } = useVoice(language);

  useEffect(() => {
    if (!isPlaying && !isPaused) {
      setActiveSpeakingMsgId(null);
    }
  }, [isPlaying, isPaused]);

  // Load centralized indexed Document Library
  const loadLibrary = () => {
    fetchDocuments({ status: "indexed" })
      .then((res) => setLibraryDocs(res.documents || []))
      .catch(() => {});
  };

  useEffect(() => {
    loadLibrary();
  }, []);

  // Close doc selector dropdown on outside click
  useEffect(() => {
    function handleOutside(e: MouseEvent) {
      if (docMenuRef.current && !docMenuRef.current.contains(e.target as Node)) {
        setIsDocDropdownOpen(false);
      }
    }
    document.addEventListener("mousedown", handleOutside);
    return () => document.removeEventListener("mousedown", handleOutside);
  }, []);

  // Load existing conversation messages AND restored document references (or reset cleanly for + New Chat)
  useEffect(() => {
    if (conversationId) {
      fetchConversation(conversationId)
        .then((conv) => {
          setActiveConvId(conv.conversation_id);
          if (conv.messages) {
            setMessages(
              conv.messages.map((m, i) => ({
                id: `msg-${i}`,
                role: m.role,
                content: m.content,
                citations: m.sources,
                related_questions: m.related_questions,
                language: m.language,
              }))
            );
          }
          if (conv.associated_documents) {
            setAssociatedDocs(conv.associated_documents);
          }
        })
        .catch(console.error);
    } else {
      setMessages([]);
      setActiveConvId(null);
      setAssociatedDocs([]);
      setIsGenerating(false);
    }
  }, [conversationId]);

  // Sync URL ?doc= preselection when navigating from Document Library
  useEffect(() => {
    if (preselectedDocParam) {
      setSelectedDocIds([preselectedDocParam]);
      setSearchScope("selected");
    }
  }, [preselectedDocParam]);

  useEffect(() => {
    if (initialQuery && messages.length === 0) {
      sendMessage(initialQuery);
    }
  }, [initialQuery]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isRecording]);

  const stopGenerating = () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    setIsGenerating(false);
  };

  const handleRegenerate = (asstMsgId: string) => {
    if (isGenerating) return;
    const asstIndex = messages.findIndex((m) => m.id === asstMsgId);
    if (asstIndex <= 0) return;
    for (let i = asstIndex - 1; i >= 0; i--) {
      if (messages[i].role === "user") {
        sendMessage(messages[i].content);
        break;
      }
    }
  };

  // Selecting a PDF attaches it in composer WITHOUT auto-sending or clearing input
  const handleFileSelect = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    if (!file.name.toLowerCase().endsWith(".pdf")) {
      alert("Please select a valid PDF document.");
      return;
    }

    const fileInfo: AttachedFileInfo = {
      file,
      name: file.name,
      sizeKb: Math.round(file.size / 1024),
      status: "uploading",
    };
    setAttachedFile(fileInfo);

    // Pre-upload & index synchronously so it gets a permanent DOC-ID and is immediately ready
    try {
      const res = await uploadDocument(file, true);
      setAttachedFile({
        ...fileInfo,
        docId: res.doc_id,
        status: res.status === "failed" ? "error" : "indexed",
      });
      loadLibrary();
    } catch (err: any) {
      console.error("Attachment upload error:", err);
      setAttachedFile({
        ...fileInfo,
        status: "error",
        errorMessage: err.message || "Upload failed",
      });
    }
  };

  const removeAttachment = () => {
    setAttachedFile(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  };

  const toggleSelectDoc = (docId: string) => {
    setSelectedDocIds((prev) => {
      const next = prev.includes(docId) ? prev.filter((id) => id !== docId) : [...prev, docId];
      setSearchScope(next.length > 0 ? "selected" : "all");
      return next;
    });
  };

  const clearSelectedDocs = () => {
    setSelectedDocIds([]);
    setSearchScope("all");
  };

  const sendMessage = async (textToSend: string) => {
    const query = textToSend.trim();
    if (!query || isGenerating) return;

    if (isRecording) {
      stopRecording();
    }

    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }
    const controller = new AbortController();
    abortControllerRef.current = controller;
    setIsGenerating(true);

    setInput("");
    const userMsgId = `user-${Date.now()}`;
    const assistantMsgId = `asst-${Date.now()}`;

    const currentAttachedName = attachedFile?.name;
    let attachedDocId = attachedFile?.docId;

    // Ensure attachment finishes indexing before sending question
    if (attachedFile && !attachedDocId && attachedFile.status !== "error") {
      try {
        const uploadRes = await uploadDocument(attachedFile.file, true);
        attachedDocId = uploadRes.doc_id;
        loadLibrary();
      } catch (err) {
        console.warn("Attachment sync retry failed:", err);
      }
    }

    setAttachedFile(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }

    setMessages((prev) => [
      ...prev,
      {
        id: userMsgId,
        role: "user",
        content: query,
        attachedDocName: currentAttachedName,
      },
      { id: assistantMsgId, role: "assistant", content: "", isStreaming: true },
    ]);

    try {
      const effectiveDocIds = selectedDocIds.length > 0 ? selectedDocIds : undefined;
      const effectiveScope = effectiveDocIds ? searchScope : "all";

      const response = await apiFetch("/api/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: controller.signal,
        body: JSON.stringify({
          query,
          conversation_id: activeConvId,
          language,
          document_ids: effectiveDocIds,
          attached_document_id: attachedDocId,
          document_id: attachedDocId || (effectiveDocIds ? effectiveDocIds[0] : undefined),
          search_scope: effectiveScope,
        }),
      });

      if (!response.ok) {
        const errData = await response.json().catch(() => ({}));
        throw new Error(errData.detail || `Chat request failed (${response.status})`);
      }
      if (!response.body) throw new Error("No response body");

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      let streamingText = "";
      let capturedCitations: Citation[] = [];
      let capturedRelated: string[] = [];
      let capturedLang: string = language;

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n\n");
        buffer = lines.pop() || "";

        for (const line of lines) {
          if (!line.startsWith("data:")) continue;
          const payloadStr = line.replace(/^data:\s*/, "").trim();
          if (payloadStr === "[DONE]") break;

          try {
            const data = JSON.parse(payloadStr);

            if (data.type === "metadata") {
              if (data.conversation_id && !activeConvId) {
                setActiveConvId(data.conversation_id);
                if (typeof window !== "undefined") {
                  window.history.replaceState(null, "", `/chat/${data.conversation_id}`);
                  window.dispatchEvent(new Event("gr-conversations-updated"));
                }
              }
              if (data.citations) {
                capturedCitations = data.citations;
              }
              if (data.detected_language) {
                capturedLang = data.detected_language;
              }
            } else if (data.type === "token") {
              streamingText += data.token;
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantMsgId
                    ? { ...m, content: streamingText, citations: capturedCitations }
                    : m
                )
              );
            } else if (data.type === "done") {
              if (data.related_questions) {
                capturedRelated = data.related_questions;
              }
              if (data.associated_documents) {
                setAssociatedDocs(data.associated_documents);
              }
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantMsgId
                    ? {
                        ...m,
                        content: data.full_answer || streamingText,
                        citations: capturedCitations,
                        related_questions: capturedRelated,
                        language: capturedLang,
                        isStreaming: false,
                      }
                    : m
                )
              );
              if (typeof window !== "undefined") {
                window.dispatchEvent(new Event("gr-conversations-updated"));
              }
            }
          } catch {}
        }
      }

      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantMsgId ? { ...m, isStreaming: false } : m
        )
      );
    } catch (e: any) {
      if (e?.name === "AbortError") {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantMsgId ? { ...m, isStreaming: false } : m
          )
        );
        return;
      }
      console.error(e);
      const fallbackErr =
        language === "mr"
          ? "माफ करा, विनंती पूर्ण करताना त्रुटी आली. कृपया पुन्हा प्रयत्न करा."
          : language === "hi"
          ? "क्षमा करें, अनुरोध पूरा करने में त्रुटि हुई। कृपया पुनः प्रयास करें।"
          : "Sorry, an error occurred while processing your request. Please try again.";

      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantMsgId
            ? {
                ...m,
                content: fallbackErr,
                isStreaming: false,
              }
            : m
        )
      );
    } finally {
      setIsGenerating(false);
      abortControllerRef.current = null;
    }
  };

  const handleCopy = (id: string, text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 2000);
  };

  const suggestionCards = [
    { icon: GraduationCap, text: t.sug_education },
    { icon: FileText, text: t.sug_summarize },
    { icon: ClipboardCheck, text: t.sug_eligibility },
    { icon: Calendar, text: t.sug_dates },
    { icon: Languages, text: t.sug_marathi_explain },
  ];

  return (
    <div className="flex flex-col h-[calc(100vh-3.5rem)] max-w-4xl mx-auto px-4 sm:px-6">
      {/* ── Active Conversation Document References Bar ──────────────── */}
      {associatedDocs.length > 0 && (
        <div className="py-2 border-b border-slate-200/70 dark:border-slate-800/80 flex flex-wrap items-center gap-2 text-[11px]">
          <span className="font-semibold text-slate-500 dark:text-slate-400 flex items-center gap-1">
            <Database size={12} className="text-[#f97316]" />
            <span>Conversation Refs:</span>
          </span>
          {associatedDocs.map((ad) => (
            <div
              key={ad.doc_id}
              className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full border ${
                ad.is_deleted
                  ? "bg-rose-50 dark:bg-rose-950/30 border-rose-200 dark:border-rose-800 text-rose-600 dark:text-rose-400"
                  : "bg-slate-100 dark:bg-slate-800/70 border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200"
              }`}
            >
              <span className="font-mono font-bold text-[10px]">{ad.doc_id}</span>
              <span className="truncate max-w-[140px]">{ad.filename}</span>
              {ad.is_deleted ? (
                <span className="text-[10px] font-semibold">(Deleted)</span>
              ) : (
                <Link
                  href={`/documents/${ad.doc_id}`}
                  className="text-[#f97316] hover:underline"
                  title="Preview Document"
                >
                  <Eye size={11} />
                </Link>
              )}
            </div>
          ))}
        </div>
      )}

      {/* ── Messages Container ────────────────────────────────────────── */}
      <div className="flex-1 overflow-y-auto py-6 space-y-6">
        {messages.length === 0 ? (
          <div className="h-full flex flex-col items-center justify-center text-center space-y-6 px-2 my-auto">
            <div className="flex flex-col items-center space-y-3">
              <MaharashtraEmblem size={56} className="shadow-md" />
              <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-slate-900 dark:text-white max-w-2xl leading-tight">
                {t.welcome_heading}
              </h1>
              <p className="text-xs sm:text-sm text-slate-500 dark:text-slate-400 max-w-xl">
                {t.welcome_subtitle}
              </p>
              <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-slate-100 dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 text-[11px] text-slate-600 dark:text-slate-300">
                <Database size={12} className="text-[#f97316]" />
                <span>
                  {libraryDocs.length} permanent document{libraryDocs.length === 1 ? "" : "s"} searchable in{" "}
                  <Link href="/documents" className="text-[#f97316] font-semibold hover:underline">
                    Document Library
                  </Link>
                </span>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 w-full max-w-2xl pt-2 text-left">
              {suggestionCards.map((card, idx) => {
                const IconComponent = card.icon;
                return (
                  <button
                    key={idx}
                    onClick={() => sendMessage(card.text)}
                    className="flex items-center gap-3 p-3.5 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/60 hover:bg-slate-50 dark:hover:bg-slate-800/60 shadow-2xs hover:shadow-xs transition-all group"
                  >
                    <div className="w-8 h-8 rounded-lg bg-orange-50 dark:bg-orange-950/40 text-[#f97316] flex items-center justify-center shrink-0 group-hover:scale-105 transition-transform">
                      <IconComponent size={17} />
                    </div>
                    <span className="text-xs sm:text-sm font-medium text-slate-700 dark:text-slate-200 group-hover:text-slate-900 dark:group-hover:text-white line-clamp-2">
                      {card.text}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        ) : (
          messages.map((msg) => (
            <div
              key={msg.id}
              className={`flex gap-3 ${
                msg.role === "user" ? "justify-end" : "justify-start"
              }`}
            >
              <div
                className={`max-w-[90%] sm:max-w-[82%] space-y-2.5 ${
                  msg.role === "user"
                    ? "bg-[#f97316] text-white px-4 py-2.5 rounded-2xl rounded-tr-xs text-xs sm:text-sm font-medium shadow-2xs"
                    : "space-y-3 text-slate-800 dark:text-slate-200 text-xs sm:text-sm leading-relaxed"
                }`}
              >
                {msg.role === "assistant" && (
                  <div className="flex items-center gap-2 text-xs font-semibold text-slate-600 dark:text-slate-400 pb-0.5">
                    <MaharashtraEmblem size={20} />
                    <span>{t.app_title}</span>
                  </div>
                )}

                {msg.role === "user" && msg.attachedDocName && (
                  <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-white/20 text-white text-xs font-normal mb-1">
                    <FileText size={13} />
                    <span className="truncate max-w-[200px]">{msg.attachedDocName}</span>
                  </div>
                )}

                <div
                  className={`prose prose-sm dark:prose-invert max-w-none leading-relaxed space-y-2 font-normal ${
                    msg.role === "user" ? "text-white prose-p:text-white" : ""
                  }`}
                >
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>
                    {msg.content}
                  </ReactMarkdown>

                  {msg.isStreaming && (
                    <span className="inline-block w-1.5 h-3.5 ml-1 bg-[#f97316] animate-pulse" />
                  )}
                </div>

                {msg.role === "assistant" && msg.citations && msg.citations.length > 0 && (
                  <div className="pt-2 border-t border-slate-200 dark:border-slate-800 space-y-1.5">
                    <span className="text-[11px] font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wider block">
                      {t.sources_citations}
                    </span>
                    <div className="flex flex-wrap gap-2">
                      {msg.citations.map((c, i) => (
                        <Link
                          key={i}
                          href={`/documents/${c.doc_id || c.document_id}?page=${c.page_number}`}
                          className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-slate-100 dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 hover:border-[#f97316] text-xs text-slate-800 dark:text-slate-200 font-medium transition-colors"
                          title={`Excerpt: "${c.excerpt}"`}
                        >
                          <BookOpen size={12} className="text-[#f97316]" />
                          {c.doc_id && (
                            <span className="font-mono text-[10px] font-bold text-[#f97316]">
                              {c.doc_id}
                            </span>
                          )}
                          <span className="truncate max-w-[140px]">{c.document_name}</span>
                          <span className="px-1.5 py-0.2 rounded bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 font-mono text-[10px] font-bold">
                            P.{c.page_number}
                          </span>
                          <ExternalLink size={11} className="text-slate-400" />
                        </Link>
                      ))}
                    </div>
                  </div>
                )}

                {msg.role === "assistant" && !msg.isStreaming && msg.content && (
                  <div className="space-y-1.5 pt-1">
                    <div className="flex flex-wrap items-center gap-2 text-muted-foreground text-xs">
                      <button
                        onClick={() => handleCopy(msg.id, msg.content)}
                        className="p-1 rounded-md hover:bg-muted transition-colors flex items-center gap-1"
                      >
                        {copiedId === msg.id ? (
                          <Check size={13} className="text-emerald-500" />
                        ) : (
                          <Copy size={13} />
                        )}
                        <span>{copiedId === msg.id ? t.copied : t.copy}</span>
                      </button>

                      {(isPlaying || isPaused) && activeSpeakingMsgId === msg.id ? (
                        <div className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-lg border border-orange-500/30 bg-orange-500/10 text-xs">
                          {isPaused ? (
                            <button
                              type="button"
                              onClick={resumeSpeech}
                              className="p-0.5 text-emerald-600 dark:text-emerald-400 hover:opacity-80"
                              title="Resume"
                            >
                              <Play size={13} />
                            </button>
                          ) : (
                            <button
                              type="button"
                              onClick={pauseSpeech}
                              className="p-0.5 text-amber-600 dark:text-amber-400 hover:opacity-80"
                              title="Pause"
                            >
                              <Pause size={13} />
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => {
                              stopSpeech();
                              setActiveSpeakingMsgId(null);
                            }}
                            className="p-0.5 text-rose-500 hover:opacity-80"
                            title={t.stop_audio}
                          >
                            <Square size={12} className="fill-current" />
                          </button>
                          <button
                            type="button"
                            onClick={replaySpeech}
                            className="p-0.5 text-foreground hover:text-[#f97316]"
                            title="Replay"
                          >
                            <RotateCcw size={12} />
                          </button>
                          <select
                            value={playbackRate}
                            onChange={(e) => setPlaybackRate(parseFloat(e.target.value))}
                            className="bg-transparent text-[11px] font-mono font-semibold text-foreground focus:outline-none cursor-pointer"
                            title="Playback speed"
                          >
                            {SPEED_OPTIONS.map((r) => (
                              <option key={r} value={r}>
                                {r}x
                              </option>
                            ))}
                          </select>
                          {speechProgress.total > 0 && (
                            <span className="text-[10px] font-mono text-muted-foreground">
                              {speechProgress.current}/{speechProgress.total}
                            </span>
                          )}
                        </div>
                      ) : (
                        <button
                          onClick={() => {
                            const msgLang = (msg.language === "mr" || msg.language === "hi" || msg.language === "en"
                              ? msg.language
                              : language) as SupportedLanguage;
                            setActiveSpeakingMsgId(msg.id);
                            speak(msg.content, msgLang);
                          }}
                          className="p-1 rounded-md hover:bg-muted transition-colors flex items-center gap-1"
                        >
                          <Volume2 size={13} />
                          <span>{t.listen}</span>
                        </button>
                      )}

                      <button
                        onClick={() => handleRegenerate(msg.id)}
                        disabled={isGenerating}
                        className="p-1 rounded-md hover:bg-muted transition-colors flex items-center gap-1 disabled:opacity-40"
                      >
                        <RotateCw size={13} />
                        <span>{t.regenerate}</span>
                      </button>
                    </div>

                    {(isPlaying || isPaused) && activeSpeakingMsgId === msg.id && voiceStatus.notice && (
                      <div className="px-2.5 py-1.5 rounded-lg bg-amber-500/10 border border-amber-500/30 text-[11px] text-amber-700 dark:text-amber-300 flex items-center gap-1.5">
                        <Info size={12} className="shrink-0" />
                        <span>{voiceStatus.notice}</span>
                      </div>
                    )}
                  </div>
                )}

                {msg.role === "assistant" &&
                  msg.related_questions &&
                  msg.related_questions.length > 0 && (
                    <div className="pt-2 space-y-1.5">
                      <span className="text-[11px] font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wider block">
                        {t.related_questions}
                      </span>
                      <div className="flex flex-wrap gap-1.5">
                        {msg.related_questions.map((q, idx) => (
                          <button
                            key={idx}
                            onClick={() => sendMessage(q)}
                            className="px-2.5 py-1 rounded-lg bg-slate-100 dark:bg-slate-800 hover:bg-orange-50 dark:hover:bg-orange-950/30 hover:border-orange-200 text-xs font-medium text-slate-700 dark:text-slate-200 border border-slate-200/70 dark:border-slate-700 transition-colors text-left"
                          >
                            {q}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
              </div>
            </div>
          ))
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* ── Fixed Bottom Floating Input Bar with Document Controls ──────────────── */}
      <div className="py-3 bg-background transition-colors">
        {/* Selected Library Document Chips & Attached PDF Chip */}
        {(selectedDocIds.length > 0 || attachedFile) && (
          <div className="flex flex-wrap items-center gap-1.5 mb-2 px-1">
            {selectedDocIds.map((id) => {
              const docObj = libraryDocs.find((d) => d.doc_id === id);
              return (
                <div
                  key={id}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-indigo-50 dark:bg-indigo-950/40 border border-indigo-200 dark:border-indigo-800 text-[11px] font-medium text-indigo-800 dark:text-indigo-200"
                >
                  <Database size={11} className="text-indigo-600 dark:text-indigo-400" />
                  <span className="font-mono font-bold text-[10px]">{id}</span>
                  <span className="truncate max-w-[140px]">
                    {docObj?.filename || "Library Doc"}
                  </span>
                  <Link
                    href={`/documents/${id}`}
                    className="hover:text-[#f97316]"
                    title="Preview PDF"
                  >
                    <Eye size={11} />
                  </Link>
                  <button
                    type="button"
                    onClick={() => toggleSelectDoc(id)}
                    className="hover:text-rose-500"
                    title="Remove selected document"
                  >
                    <X size={12} />
                  </button>
                </div>
              );
            })}

            {selectedDocIds.length > 0 && (
              <button
                type="button"
                onClick={clearSelectedDocs}
                className="text-[11px] text-slate-500 hover:text-slate-800 dark:hover:text-slate-200 underline px-1"
              >
                Search All Docs
              </button>
            )}
          </div>
        )}

        <div className="relative bg-card border border-border rounded-2xl shadow-sm focus-within:border-[#f97316] transition-all p-1.5">
          {/* Temporarily Attached PDF Pill (Stays in composer until sent) */}
          {attachedFile && (
            <div className="mx-2 my-1.5 px-3 py-1.5 rounded-xl bg-orange-50 dark:bg-orange-950/40 border border-orange-200 dark:border-orange-800/60 flex items-center justify-between text-xs">
              <div className="flex items-center gap-2 min-w-0">
                <FileText size={16} className="text-[#f97316] shrink-0" />
                <span className="text-[10px] font-bold uppercase px-1.5 py-0.5 rounded bg-orange-500/15 text-[#f97316]">
                  Attached PDF
                </span>
                <span className="font-semibold text-slate-800 dark:text-slate-200 truncate max-w-xs">
                  {attachedFile.name}
                </span>
                <span className="text-[11px] text-slate-500">
                  ({attachedFile.sizeKb} KB)
                </span>
                {attachedFile.docId && (
                  <span className="font-mono text-[10px] font-bold text-slate-600 dark:text-slate-300">
                    · {attachedFile.docId}
                  </span>
                )}
                <span className="px-1.5 py-0.5 rounded text-[10px] font-bold bg-[#f97316]/10 text-[#f97316]">
                  {attachedFile.status === "uploading"
                    ? t.uploading
                    : attachedFile.status === "error"
                    ? "Failed"
                    : t.ready_to_send}
                </span>
              </div>
              <button
                type="button"
                onClick={removeAttachment}
                className="p-1 rounded-md text-slate-400 hover:text-red-500 hover:bg-orange-100 dark:hover:bg-orange-900/40 transition-colors"
                title={t.remove_attachment}
              >
                <X size={15} />
              </button>
            </div>
          )}

          {isRecording && (
            <div className="px-3 py-1.5 mb-1.5 rounded-xl bg-red-500/10 text-red-600 dark:text-red-400 text-xs font-medium flex items-center justify-between animate-pulse">
              <span className="flex items-center gap-2">
                <span className="w-2 h-2 rounded-full bg-red-500" />
                Listening...
              </span>
              <button
                type="button"
                onClick={stopRecording}
                className="text-[11px] font-bold underline"
              >
                Done
              </button>
            </div>
          )}

          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage(input);
            }}
            className="flex items-center gap-1.5 px-1"
          >
            {/* Paperclip: Attach PDF to current message */}
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              className="p-2 rounded-xl text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
              title={t.attach_pdf}
            >
              <Paperclip size={18} />
            </button>
            <input
              type="file"
              ref={fileInputRef}
              accept=".pdf"
              onChange={handleFileSelect}
              className="hidden"
            />

            {/* Document Scope Selector Dropdown (Search All vs Selected Library Docs) */}
            <div className="relative" ref={docMenuRef}>
              <button
                type="button"
                onClick={() => setIsDocDropdownOpen(!isDocDropdownOpen)}
                className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl text-[11px] font-semibold border transition-colors ${
                  selectedDocIds.length > 0
                    ? "bg-indigo-50 dark:bg-indigo-950/40 border-indigo-200 dark:border-indigo-800 text-indigo-700 dark:text-indigo-300"
                    : "bg-slate-50 dark:bg-slate-800/70 border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white"
                }`}
                title="Select Document Search Scope"
              >
                <FolderOpen size={13} className="text-[#f97316]" />
                <span className="hidden sm:inline max-w-[115px] truncate">
                  {selectedDocIds.length === 0
                    ? "All Documents"
                    : selectedDocIds.length === 1
                    ? selectedDocIds[0]
                    : `${selectedDocIds.length} Docs`}
                </span>
                <ChevronDown size={12} />
              </button>

              {isDocDropdownOpen && (
                <div className="absolute bottom-full left-0 mb-2 w-80 rounded-2xl bg-popover text-popover-foreground border border-border shadow-xl p-2 z-50 text-xs space-y-1">
                  <div className="px-2.5 py-1.5 flex items-center justify-between border-b border-slate-100 dark:border-slate-800">
                    <span className="font-bold text-slate-700 dark:text-slate-200">
                      Search Scope (Document Library)
                    </span>
                    <Link
                      href="/documents"
                      className="text-[11px] text-[#f97316] font-semibold hover:underline"
                    >
                      Manage
                    </Link>
                  </div>

                  <button
                    type="button"
                    onClick={() => {
                      clearSelectedDocs();
                      setIsDocDropdownOpen(false);
                    }}
                    className={`w-full flex items-center justify-between px-2.5 py-2 rounded-xl text-left transition-colors ${
                      selectedDocIds.length === 0
                        ? "bg-orange-50 dark:bg-orange-950/30 text-[#f97316] font-semibold"
                        : "hover:bg-slate-50 dark:hover:bg-slate-800/60 text-slate-700 dark:text-slate-200"
                    }`}
                  >
                    <div className="flex items-center gap-2">
                      <Database size={14} />
                      <span>Search all indexed documents ({libraryDocs.length})</span>
                    </div>
                    {selectedDocIds.length === 0 && <Check size={14} />}
                  </button>

                  <div className="max-h-56 overflow-y-auto space-y-0.5 pt-1">
                    {libraryDocs.map((doc) => {
                      const checked = selectedDocIds.includes(doc.doc_id);
                      return (
                        <button
                          key={doc.doc_id}
                          type="button"
                          onClick={() => toggleSelectDoc(doc.doc_id)}
                          className={`w-full flex items-center justify-between px-2.5 py-2 rounded-xl text-left transition-colors ${
                            checked
                              ? "bg-indigo-50 dark:bg-indigo-950/40 text-indigo-700 dark:text-indigo-200 font-medium"
                              : "hover:bg-slate-50 dark:hover:bg-slate-800/60 text-slate-700 dark:text-slate-300"
                          }`}
                        >
                          <div className="min-w-0 pr-2">
                            <div className="flex items-center gap-1.5">
                              <span className="font-mono text-[10px] font-bold text-[#f97316]">
                                {doc.doc_id}
                              </span>
                              <span className="truncate text-[11px] font-semibold">
                                {doc.filename}
                              </span>
                            </div>
                            <p className="text-[10px] text-slate-400 truncate">
                              {doc.title_mr || doc.title}
                            </p>
                          </div>
                          {checked && <Check size={14} className="shrink-0 text-indigo-500" />}
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>

            {/* Main Text Input */}
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={
                isRecording
                  ? "Speaking... (Your transcript appears here)"
                  : t.input_placeholder
              }
              className="w-full bg-transparent px-2 py-2 text-xs sm:text-sm focus:outline-none text-slate-900 dark:text-slate-100 placeholder:text-slate-400"
            />

            {/* Voice Recording Button */}
            <button
              type="button"
              onClick={() => {
                if (isRecording) {
                  stopRecording();
                } else {
                  startRecording((transcriptText) => {
                    setInput(transcriptText);
                  });
                }
              }}
              className={`p-2 rounded-xl transition-all ${
                isRecording
                  ? "bg-red-500 text-white"
                  : "text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800"
              }`}
              title={isRecording ? "Stop voice recording" : "Voice input"}
            >
              {isRecording ? <MicOff size={18} /> : <Mic size={18} />}
            </button>

            {isGenerating ? (
              <button
                type="button"
                onClick={stopGenerating}
                className="p-2 rounded-xl bg-red-600 text-white hover:bg-red-700 transition-all active:scale-95 flex items-center gap-1 shadow-xs"
                title={t.stop}
              >
                <Square size={15} className="fill-current" />
                <span className="text-xs font-semibold pr-1 hidden sm:inline">{t.stop}</span>
              </button>
            ) : (
              <button
                type="submit"
                disabled={!input.trim()}
                className="p-2.5 rounded-xl bg-[#f97316] hover:bg-[#ea580c] text-white disabled:opacity-30 transition-all active:scale-95 shadow-xs"
                title="Send question"
              >
                <Send size={16} />
              </button>
            )}
          </form>
        </div>

        {voiceError && (
          <p className="text-center text-[11px] text-red-500 mt-1.5">
            {voiceError}
          </p>
        )}

        <p className="text-center text-[10px] text-slate-400 dark:text-slate-500 mt-1.5">
          {t.disclaimer}
        </p>
      </div>
    </div>
  );
}

export default function ChatPage() {
  return (
    <Suspense
      fallback={
        <div className="p-8 text-center text-xs text-slate-400">
          Loading GR Sarthi...
        </div>
      }
    >
      <ChatContent />
    </Suspense>
  );
}
