"use client";

import { Suspense, useEffect, useState } from "react";
import { useSearchParams, useRouter } from "next/navigation";
import Link from "next/link";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { BookOpen, Copy, Check, Sparkles, Volume2, Square, MessageSquare, Layers } from "lucide-react";
import { DocumentItem, fetchDocuments, summarizeDocument } from "@/lib/api";
import { LANGUAGES, SupportedLanguage } from "@/lib/constants";
import { useVoice } from "@/hooks/useVoice";

type SummaryType = "detailed" | "short" | "section_wise";

function SummarizerContent() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const preselectedDocId = searchParams.get("doc");

  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [selectedDocId, setSelectedDocId] = useState<string>(preselectedDocId || "");
  const [language, setLanguage] = useState<SupportedLanguage>("mr");
  const [summaryType, setSummaryType] = useState<SummaryType>("detailed");
  const [summary, setSummary] = useState<string>("");
  const [loading, setLoading] = useState(false);
  const [copied, setCopied] = useState(false);

  const { speak, stopSpeech, isPlaying } = useVoice(language);

  useEffect(() => {
    fetchDocuments().then((res) => {
      setDocuments(res.documents);
      if (!selectedDocId && res.documents.length > 0) {
        setSelectedDocId(res.documents[0].doc_id);
      }
    });
  }, []);

  const handleGenerate = async () => {
    if (!selectedDocId) return;
    if (isPlaying) stopSpeech();
    setLoading(true);
    setSummary("");
    try {
      const res = await summarizeDocument(selectedDocId, language, summaryType);
      setSummary(res.summary_markdown);
    } catch (e) {
      console.error(e);
      setSummary("Failed to generate summary. Please ensure backend is running.");
    } finally {
      setLoading(false);
    }
  };

  const handleCopy = () => {
    navigator.clipboard.writeText(summary);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleTTS = () => {
    if (isPlaying) {
      stopSpeech();
    } else if (summary) {
      // Remove Markdown headers and asterisks for cleaner audio
      const cleanText = summary
        .replace(/#+\s*/g, "")
        .replace(/\*\*+/g, "")
        .replace(/\[Doc:[^\]]+\]/g, "")
        .slice(0, 1500);
      speak(cleanText);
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
          Generate structured, executive takeaways covering decisions, statutory provisions, and mandatory conditions across full documents.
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
                  {d.gr_number ? `[${d.gr_number}] ` : ""}
                  {d.title_mr || d.title}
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
            <span>Summary Style & Depth</span>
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
          <span>{loading ? "Analyzing Complete Document & Extracting Facts..." : "Generate Structured Summary"}</span>
        </button>
      </div>

      {/* ── Output Summary ───────────────────────────────────────────── */}
      {summary && (
        <div className="p-6 sm:p-8 rounded-2xl bg-card border shadow-sm space-y-4">
          <div className="flex items-center justify-between pb-3 border-b">
            <span className="text-xs font-bold uppercase tracking-wider text-primary flex items-center gap-1.5">
              <BookOpen size={14} />
              <span>
                {summaryType === "short"
                  ? "Executive Briefing (संक्षिप्त गोषवारा)"
                  : summaryType === "section_wise"
                  ? "Section-wise Analysis (विभागवार विश्लेषण)"
                  : "Administrative Summary (सविस्तर सारांश)"}
              </span>
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={handleTTS}
                className="inline-flex items-center gap-1 text-xs px-2.5 py-1 rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-muted text-muted-foreground hover:text-foreground transition-colors"
                title={isPlaying ? "Stop Voice" : "Listen to Summary"}
              >
                {isPlaying ? <Square size={13} className="text-rose-500 fill-current" /> : <Volume2 size={13} />}
                <span>{isPlaying ? "Stop" : "Listen"}</span>
              </button>

              <button
                type="button"
                onClick={handleCopy}
                className="inline-flex items-center gap-1 text-xs px-2.5 py-1 rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-muted text-muted-foreground hover:text-foreground transition-colors"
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

          <div className="prose prose-sm dark:prose-invert max-w-none leading-relaxed">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>
              {summary}
            </ReactMarkdown>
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
