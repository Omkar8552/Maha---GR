"use client";

import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  BookOpen,
  Copy,
  Check,
  Sparkles,
  Volume2,
  Square,
  Pause,
  Play,
  RotateCcw,
  MessageSquare,
  Layers,
  Info,
  BookmarkPlus,
  Trash2,
  BookmarkCheck,
} from "lucide-react";
import {
  DocumentItem,
  SavedSummaryItem,
  deleteSavedSummary,
  fetchDocuments,
  fetchSavedSummaries,
  saveSummary,
  summarizeDocument,
} from "@/lib/api";
import { LANGUAGES, SupportedLanguage } from "@/lib/constants";
import { useVoice } from "@/hooks/useVoice";

type SummaryType = "detailed" | "short" | "section_wise";

const SPEED_OPTIONS = [0.75, 1.0, 1.25, 1.5];

function SummarizerContent() {
  const searchParams = useSearchParams();
  const preselectedDocId = searchParams.get("doc");

  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [selectedDocId, setSelectedDocId] = useState<string>(preselectedDocId || "");
  const [language, setLanguage] = useState<SupportedLanguage>("mr");
  const [summaryType, setSummaryType] = useState<SummaryType>("detailed");
  const [summary, setSummary] = useState<string>("");
  const [summaryTitle, setSummaryTitle] = useState<string>("");
  const [loading, setLoading] = useState(false);
  const [copied, setCopied] = useState(false);
  const [saving, setSaving] = useState(false);
  const [savedNotice, setSavedNotice] = useState(false);
  const [savedList, setSavedList] = useState<SavedSummaryItem[]>([]);

  const {
    speak,
    pauseSpeech,
    resumeSpeech,
    stopSpeech,
    replaySpeech,
    playbackRate,
    setPlaybackRate,
    progress,
    isPlaying,
    isPaused,
    voiceStatus,
    errorMessage: voiceError,
  } = useVoice(language);

  useEffect(() => {
    fetchDocuments({ status: "indexed" }).then((res) => {
      setDocuments(res.documents);
      if (!selectedDocId && res.documents.length > 0) {
        setSelectedDocId(res.documents[0].doc_id);
      }
    }).catch(() => {});

    fetchSavedSummaries().then(setSavedList).catch(() => {});
  }, []);

  const handleGenerate = async () => {
    if (!selectedDocId) return;
    if (isPlaying || isPaused) stopSpeech();
    setLoading(true);
    setSummary("");
    setSavedNotice(false);
    try {
      const res = await summarizeDocument(selectedDocId, language, summaryType);
      setSummary(res.summary_markdown);
      setSummaryTitle(res.title || selectedDocId);
    } catch (e) {
      console.error(e);
      setSummary("Failed to generate summary. Please ensure backend is running.");
    } finally {
      setLoading(false);
    }
  };

  const handleSaveSummary = async () => {
    if (!selectedDocId || !summary) return;
    setSaving(true);
    try {
      const saved = await saveSummary({
        doc_id: selectedDocId,
        title: summaryTitle || selectedDocId,
        language,
        summary_type: summaryType,
        summary_markdown: summary,
      });
      setSavedList((prev) => [saved, ...prev]);
      setSavedNotice(true);
      setTimeout(() => setSavedNotice(false), 3000);
    } catch (err) {
      console.error("Failed to save summary:", err);
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteSaved = async (id: number) => {
    try {
      await deleteSavedSummary(id);
      setSavedList((prev) => prev.filter((item) => item.id !== id));
    } catch (err) {
      console.error("Failed to delete saved summary:", err);
    }
  };

  const handleCopy = () => {
    navigator.clipboard.writeText(summary);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleTTS = () => {
    if (isPlaying || isPaused) {
      stopSpeech();
    } else if (summary) {
      speak(summary, language);
    }
  };

  return (
    <div className="max-w-4xl mx-auto px-6 py-8 space-y-8">
      {/* ── Title ────────────────────────────────────────────────────── */}
      <div className="space-y-1">
        <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-primary/10 text-primary text-xs font-semibold">
          <Sparkles size={13} />
          <span>GR Intelligence</span>
        </div>
        <h1 className="text-2xl sm:text-3xl font-extrabold text-foreground tracking-tight">
          GR Summarizer (शासन निर्णय सारांश)
        </h1>
        <p className="text-sm text-muted-foreground">
          Generate comprehensive, structured summaries covering purpose, provisions, eligibility, rules, financial details, authorities, and timelines across entire GR documents.
        </p>
      </div>

      {/* ── Configuration Form ───────────────────────────────────────── */}
      <div className="p-6 rounded-2xl bg-card border shadow-xs space-y-5">
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div className="sm:col-span-2 space-y-1.5">
            <label className="text-xs font-bold text-foreground uppercase tracking-wider">
              Select Document
            </label>
            <select
              value={selectedDocId}
              onChange={(e) => setSelectedDocId(e.target.value)}
              className="w-full bg-muted/60 border rounded-xl py-2 px-3 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/20"
            >
              {documents.map((d) => (
                <option key={d.doc_id} value={d.doc_id}>
                  {d.doc_id} · {d.gr_number ? `[${d.gr_number}] ` : ""}
                  {d.title_mr || d.title || d.filename}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1.5">
            <label className="text-xs font-bold text-foreground uppercase tracking-wider">
              Summary Language
            </label>
            <select
              value={language}
              onChange={(e) => setLanguage(e.target.value as SupportedLanguage)}
              className="w-full bg-muted/60 border rounded-xl py-2 px-3 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/20"
            >
              {LANGUAGES.map((l) => (
                <option key={l.code} value={l.code}>
                  {l.flag} {l.nativeName}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* ── Summary Type Selector ────────────────────────────────────── */}
        <div className="space-y-1.5">
          <label className="text-xs font-bold text-foreground uppercase tracking-wider flex items-center gap-1.5">
            <Layers size={13} className="text-primary" />
            <span>Summary Detail Level</span>
          </label>
          <div className="grid grid-cols-3 gap-2 p-1 bg-muted/50 rounded-xl border">
            <button
              type="button"
              onClick={() => setSummaryType("detailed")}
              className={`py-2 px-3 rounded-lg text-xs font-semibold transition-all ${
                summaryType === "detailed"
                  ? "bg-primary text-primary-foreground shadow-xs"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              Detailed (तपशीलवार)
            </button>
            <button
              type="button"
              onClick={() => setSummaryType("short")}
              className={`py-2 px-3 rounded-lg text-xs font-semibold transition-all ${
                summaryType === "short"
                  ? "bg-primary text-primary-foreground shadow-xs"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              Short (संक्षिप्त)
            </button>
            <button
              type="button"
              onClick={() => setSummaryType("section_wise")}
              className={`py-2 px-3 rounded-lg text-xs font-semibold transition-all ${
                summaryType === "section_wise"
                  ? "bg-primary text-primary-foreground shadow-xs"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              Section-wise (विभागवार)
            </button>
          </div>
        </div>

        <button
          onClick={handleGenerate}
          disabled={loading || !selectedDocId}
          className="w-full py-3 rounded-xl bg-primary text-primary-foreground font-semibold text-sm hover:opacity-90 disabled:opacity-50 transition-all flex items-center justify-center gap-2 shadow-sm"
        >
          <Sparkles size={16} />
          <span>{loading ? "Analyzing Complete Document & Extracting All Sections..." : "Generate Structured Summary"}</span>
        </button>
      </div>

      {/* ── Output Summary ───────────────────────────────────────────── */}
      {summary && (
        <div className="p-6 sm:p-8 rounded-2xl bg-card border shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b">
            <span className="text-xs font-bold uppercase tracking-wider text-primary flex items-center gap-1.5">
              <BookOpen size={14} />
              <span>
                {summaryType === "short"
                  ? "Executive Briefing (संक्षिप्त गोषवारा)"
                  : summaryType === "section_wise"
                  ? "Section-wise Analysis (विभागवार विश्लेषण)"
                  : "Comprehensive Administrative Summary (सविस्तर सारांश)"}
              </span>
            </span>

            <div className="flex flex-wrap items-center gap-1.5">
              {/* Full Audio Playback Controls */}
              {!(isPlaying || isPaused) ? (
                <button
                  type="button"
                  onClick={handleTTS}
                  className="inline-flex items-center gap-1 text-xs px-2.5 py-1 rounded-lg border border-border hover:bg-muted text-muted-foreground hover:text-foreground transition-colors"
                  title="Listen to complete summary"
                >
                  <Volume2 size={13} />
                  <span>Listen</span>
                </button>
              ) : (
                <div className="inline-flex items-center gap-1 px-2 py-1 rounded-lg border border-orange-500/30 bg-orange-500/10 text-xs">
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
                    onClick={stopSpeech}
                    className="p-0.5 text-rose-500 hover:opacity-80"
                    title="Stop"
                  >
                    <Square size={12} className="fill-current" />
                  </button>
                  <button
                    type="button"
                    onClick={replaySpeech}
                    className="p-0.5 text-foreground hover:text-primary"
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
                  {progress.total > 0 && (
                    <span className="text-[10px] font-mono text-muted-foreground pl-1">
                      {progress.current}/{progress.total}
                    </span>
                  )}
                </div>
              )}

              <button
                type="button"
                onClick={handleSaveSummary}
                disabled={saving}
                className="inline-flex items-center gap-1 text-xs px-2.5 py-1 rounded-lg border border-border hover:bg-muted text-muted-foreground hover:text-foreground transition-colors"
                title="Save summary to your account"
              >
                {savedNotice ? <BookmarkCheck size={14} className="text-emerald-500" /> : <BookmarkPlus size={14} />}
                <span>{savedNotice ? "Saved" : "Save"}</span>
              </button>

              <button
                type="button"
                onClick={handleCopy}
                className="inline-flex items-center gap-1 text-xs px-2.5 py-1 rounded-lg border border-border hover:bg-muted text-muted-foreground hover:text-foreground transition-colors"
              >
                {copied ? <Check size={14} className="text-emerald-500" /> : <Copy size={14} />}
                <span>{copied ? "Copied" : "Copy"}</span>
              </button>

              <Link
                href={`/chat?doc=${selectedDocId}`}
                className="inline-flex items-center gap-1 text-xs px-2.5 py-1 rounded-lg bg-primary/10 text-primary hover:bg-primary/20 transition-colors font-medium"
              >
                <MessageSquare size={13} />
                <span>Ask Questions</span>
              </Link>
            </div>
          </div>

          {(isPlaying || isPaused) && voiceStatus.notice && (
            <div className="p-2.5 rounded-xl bg-amber-500/10 border border-amber-500/30 text-[11px] text-amber-700 dark:text-amber-300 flex items-center gap-2">
              <Info size={13} className="shrink-0" />
              <span>{voiceStatus.notice}</span>
            </div>
          )}

          {voiceError && (
            <div className="p-2.5 rounded-xl bg-rose-500/10 border border-rose-500/30 text-[11px] text-rose-600 dark:text-rose-400">
              {voiceError}
            </div>
          )}

          <div className="prose prose-sm dark:prose-invert max-w-none leading-relaxed">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{summary}</ReactMarkdown>
          </div>
        </div>
      )}

      {/* ── User Saved Summaries ────────────────────────────────────── */}
      {savedList.length > 0 && (
        <div className="p-6 rounded-2xl bg-card border shadow-xs space-y-4">
          <h2 className="text-sm font-bold uppercase tracking-wider text-foreground flex items-center gap-2">
            <BookmarkCheck size={15} className="text-primary" />
            <span>Saved Summaries (Your Private Library)</span>
          </h2>
          <div className="space-y-2.5">
            {savedList.map((item) => (
              <div
                key={item.id}
                className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 p-3 rounded-xl border border-border bg-muted/30"
              >
                <div className="min-w-0">
                  <button
                    type="button"
                    onClick={() => {
                      setSelectedDocId(item.doc_id);
                      if (item.language === "mr" || item.language === "hi" || item.language === "en") {
                        setLanguage(item.language);
                      }
                      if (item.summary_type === "short" || item.summary_type === "detailed" || item.summary_type === "section_wise") {
                        setSummaryType(item.summary_type);
                      }
                      setSummaryTitle(item.title);
                      setSummary(item.summary_markdown);
                    }}
                    className="text-left text-xs font-bold text-foreground hover:text-primary truncate block"
                  >
                    {item.title}
                  </button>
                  <div className="text-[11px] text-muted-foreground">
                    {item.doc_id} · {item.language.toUpperCase()} · {item.summary_type}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => handleDeleteSaved(item.id)}
                  className="self-end sm:self-center p-1.5 rounded-lg text-muted-foreground hover:text-rose-500 hover:bg-rose-500/10 transition-colors"
                  title="Delete saved summary"
                >
                  <Trash2 size={14} />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

export default function SummarizerPage() {
  return (
    <Suspense fallback={<div className="p-8 text-center text-sm text-muted-foreground">Loading summarizer...</div>}>
      <SummarizerContent />
    </Suspense>
  );
}
