"use client";

import { useEffect, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { GitCompare, Sparkles, CheckSquare, Square } from "lucide-react";
import { DocumentItem, compareDocuments, fetchDocuments } from "@/lib/api";
import { LANGUAGES, SupportedLanguage } from "@/lib/constants";

export default function ComparePage() {
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);
  const [language, setLanguage] = useState<SupportedLanguage>("mr");
  const [comparison, setComparison] = useState<string>("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    fetchDocuments().then((res) => {
      setDocuments(res.documents);
      if (res.documents.length >= 2) {
        setSelectedDocIds([res.documents[0].doc_id, res.documents[1].doc_id]);
      } else if (res.documents.length === 1) {
        setSelectedDocIds([res.documents[0].doc_id]);
      }
    });
  }, []);

  const toggleSelect = (docId: string) => {
    if (selectedDocIds.includes(docId)) {
      setSelectedDocIds(selectedDocIds.filter((id) => id !== docId));
    } else {
      if (selectedDocIds.length >= 4) {
        alert("Maximum 4 documents can be compared simultaneously.");
        return;
      }
      setSelectedDocIds([...selectedDocIds, docId]);
    }
  };

  const handleCompare = async () => {
    if (selectedDocIds.length < 2) {
      alert("Please select at least two documents to compare.");
      return;
    }
    setLoading(true);
    setComparison("");
    try {
      const res = await compareDocuments(selectedDocIds, language);
      setComparison(res.comparison_markdown);
    } catch (e) {
      console.error(e);
      setComparison("Failed to generate document comparison.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="max-w-5xl mx-auto px-6 py-8 space-y-8">
      {/* ── Title ────────────────────────────────────────────────────── */}
      <div className="space-y-1">
        <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-indigo-500/10 text-indigo-500 text-xs font-semibold">
          <GitCompare size={13} />
          <span>Policy Analysis</span>
        </div>
        <h1 className="text-2xl sm:text-3xl font-extrabold text-foreground tracking-tight">
          Compare Government Resolutions (शासन निर्णय तुलना)
        </h1>
        <p className="text-sm text-muted-foreground">
          Compare multiple resolutions side-by-side to detect policy amendments, modified conditions, and legal differences.
        </p>
      </div>

      {/* ── Document Picker ─────────────────────────────────────────── */}
      <div className="p-6 rounded-2xl bg-card border shadow-xs space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-xs font-bold uppercase tracking-wider text-muted-foreground">
            Select 2 to 4 Resolutions to Compare ({selectedDocIds.length} selected)
          </h2>
          <select
            value={language}
            onChange={(e) => setLanguage(e.target.value as SupportedLanguage)}
            className="bg-muted border rounded-xl py-1 px-3 text-xs text-foreground"
          >
            {LANGUAGES.map((l) => (
              <option key={l.code} value={l.code}>
                {l.flag} {l.nativeName}
              </option>
            ))}
          </select>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 max-h-60 overflow-y-auto">
          {documents.map((doc) => {
            const isSelected = selectedDocIds.includes(doc.doc_id);
            return (
              <div
                key={doc.doc_id}
                onClick={() => toggleSelect(doc.doc_id)}
                className={`p-3.5 rounded-xl border cursor-pointer transition-all flex items-start gap-3 ${
                  isSelected
                    ? "bg-primary/5 border-primary shadow-xs"
                    : "bg-muted/30 hover:bg-muted/60 border-border"
                }`}
              >
                <div className="mt-0.5 text-primary">
                  {isSelected ? <CheckSquare size={16} /> : <Square size={16} />}
                </div>
                <div className="space-y-1 flex-1">
                  <span className="font-mono text-[10px] text-muted-foreground block font-bold">
                    {doc.gr_number || "TPS-3026/69/CR-300/2026/UD-30"}
                  </span>
                  <h4 className="font-semibold text-xs text-foreground line-clamp-1">
                    {doc.title_mr || doc.title}
                  </h4>
                  <p className="text-[11px] text-muted-foreground">
                    {doc.department?.name || "Urban Development"}
                  </p>
                </div>
              </div>
            );
          })}
        </div>

        <button
          onClick={handleCompare}
          disabled={loading || selectedDocIds.length < 2}
          className="w-full py-3 rounded-xl bg-primary text-primary-foreground font-semibold text-sm hover:opacity-90 disabled:opacity-50 transition-all flex items-center justify-center gap-2 shadow-sm"
        >
          <GitCompare size={16} />
          <span>{loading ? "Comparing Documents..." : "Generate Side-by-Side Comparison"}</span>
        </button>
      </div>

      {/* ── Comparison Output Table ──────────────────────────────────── */}
      {comparison && (
        <div className="p-6 sm:p-8 rounded-2xl bg-card border shadow-sm space-y-4">
          <h3 className="font-bold text-base text-foreground pb-2 border-b">
            Comparison Results & Policy Differences
          </h3>
          <div className="prose prose-sm dark:prose-invert max-w-none leading-relaxed overflow-x-auto">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>
              {comparison}
            </ReactMarkdown>
          </div>
        </div>
      )}
    </div>
  );
}
