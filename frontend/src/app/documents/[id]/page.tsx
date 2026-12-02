"use client";

import { Suspense, useEffect, useState } from "react";
import { useParams, useSearchParams } from "next/navigation";
import Link from "next/link";
import {
  ArrowLeft,
  Calendar,
  Download,
  MessageSquare,
  Sparkles,
} from "lucide-react";
import { DocumentItem, fetchDocument } from "@/lib/api";
import { formatDate } from "@/lib/utils";

function DocumentDetailContent() {
  const params = useParams();
  const searchParams = useSearchParams();
  const docId = params?.id as string;
  const initialPage = searchParams.get("page") ? parseInt(searchParams.get("page")!) : 1;

  const [document, setDocument] = useState<DocumentItem | null>(null);
  const [currentPage, setCurrentPage] = useState<number>(initialPage);

  useEffect(() => {
    if (docId) {
      fetchDocument(docId)
        .then((doc) => setDocument(doc))
        .catch(console.error);
    }
  }, [docId]);

  const pdfUrl = `/api/documents/${docId}/pdf#page=${currentPage}`;

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 py-6 space-y-5">
      {/* ── Top Bar ──────────────────────────────────────────────────── */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b">
        <div className="flex items-center gap-2.5">
          <Link
            href="/documents"
            className="p-1.5 rounded-lg hover:bg-secondary text-muted-foreground hover:text-foreground transition-colors"
            title="Back to Explorer"
          >
            <ArrowLeft size={16} />
          </Link>
          <div>
            <div className="flex items-center gap-2">
              {document?.doc_id && (
                <span className="px-2 py-0.5 rounded bg-slate-900 dark:bg-slate-800 text-white font-mono text-[10px] font-bold">
                  {document.doc_id}
                </span>
              )}
              <span className="text-[10px] uppercase font-bold tracking-wider text-muted-foreground">
                {document?.department?.name || "General Administration"}
              </span>
            </div>
            <h1 className="text-base sm:text-lg font-bold text-foreground truncate max-w-xl">
              {document?.title_mr || document?.title || document?.filename || "Government Resolution"}
            </h1>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <Link
            href={`/chat?doc=${docId}`}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-foreground text-background text-xs font-medium hover:opacity-90 shadow-2xs transition-all"
          >
            <MessageSquare size={13} />
            <span>Ask AI about this GR</span>
          </Link>

          <a
            href={`/api/documents/${docId}/pdf`}
            download={document?.filename || "document.pdf"}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border bg-card hover:bg-secondary text-xs font-medium text-foreground transition-colors"
          >
            <Download size={13} />
            <span className="hidden sm:inline">Download</span>
          </a>
        </div>
      </div>

      {/* ── Main Content: Metadata Sidebar + PDF Viewer ──────────────── */}
      <div className="grid grid-cols-1 lg:grid-cols-4 gap-5 h-[calc(100vh-12rem)]">
        {/* Left: Metadata Details */}
        <div className="lg:col-span-1 p-4 rounded-xl bg-card border shadow-2xs space-y-4 overflow-y-auto">
          <div className="space-y-0.5">
            <span className="text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">
              Permanent Document ID
            </span>
            <p className="font-mono text-xs font-bold text-[#f97316]">
              {document?.doc_id || docId}
            </p>
          </div>

          <div className="space-y-0.5">
            <span className="text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">
              GR Number / क्रमांक
            </span>
            <p className="font-mono text-xs font-bold text-foreground">
              {document?.gr_number || "N/A"}
            </p>
          </div>

          <div className="space-y-0.5">
            <span className="text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">
              Status / Indexing
            </span>
            <p className="text-xs font-medium text-foreground">
              {document?.processing_stage || document?.status} ({document?.total_chunks || 0} chunks)
            </p>
          </div>

          <div className="space-y-0.5">
            <span className="text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">
              Publication Date / दिनांक
            </span>
            <p className="text-xs font-medium text-foreground flex items-center gap-1">
              <Calendar size={12} />
              {formatDate(document?.publication_date)}
            </p>
          </div>

          <div className="space-y-0.5">
            <span className="text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">
              Total Pages / पृष्ठ संख्या
            </span>
            <p className="text-xs font-medium text-foreground">
              {document?.total_pages || 10} Pages
            </p>
          </div>

          {/* Quick Page Jump */}
          <div className="pt-3 border-t space-y-2">
            <span className="text-xs font-bold text-foreground">Jump to Page</span>
            <div className="grid grid-cols-5 gap-1.5 pt-0.5">
              {Array.from({ length: document?.total_pages || 10 }, (_, i) => i + 1).map((pg) => (
                <button
                  key={pg}
                  onClick={() => setCurrentPage(pg)}
                  className={`py-1 text-xs font-medium rounded border transition-all ${
                    currentPage === pg
                      ? "bg-foreground text-background font-bold border-foreground"
                      : "bg-secondary/60 hover:bg-secondary text-foreground"
                  }`}
                >
                  P.{pg}
                </button>
              ))}
            </div>
          </div>

          <div className="pt-3 border-t space-y-1.5">
            <span className="text-xs font-bold text-foreground">Quick Action</span>
            <Link
              href={`/summarize?doc=${docId}`}
              className="w-full inline-flex items-center justify-center gap-1.5 py-1.5 rounded-lg bg-secondary hover:bg-secondary/80 text-xs font-medium transition-colors"
            >
              <Sparkles size={13} />
              <span>Summarize this Order</span>
            </Link>
          </div>
        </div>

        {/* Right: Embedded PDF Frame */}
        <div className="lg:col-span-3 rounded-xl bg-card border shadow-2xs overflow-hidden flex flex-col">
          <div className="bg-secondary/40 px-3 py-1.5 text-xs text-muted-foreground border-b flex items-center justify-between">
            <span className="font-medium text-foreground">{document?.filename}</span>
            <span>Page {currentPage}</span>
          </div>

          <div className="flex-1 w-full bg-neutral-900 flex items-center justify-center">
            <iframe
              src={pdfUrl}
              className="w-full h-full border-0"
              title="Government Resolution PDF Viewer"
            />
          </div>
        </div>
      </div>
    </div>
  );
}

export default function DocumentDetailPage() {
  return (
    <Suspense fallback={<div className="p-8 text-center text-xs text-muted-foreground">Loading document...</div>}>
      <DocumentDetailContent />
    </Suspense>
  );
}
