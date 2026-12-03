"use client";

import React, { useCallback, useEffect, useState, useRef } from "react";
import Link from "next/link";
import {
  AlertCircle,
  ArrowUpDown,
  Calendar,
  CheckCircle2,
  Clock,
  DownloadCloud,
  Eye,
  FileText,
  Filter,
  FolderOpen,
  HardDrive,
  Languages,
  Loader2,
  MessageSquare,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
  UploadCloud,
} from "lucide-react";
import {
  DocumentItem,
  deleteDocument,
  fetchDashboardStats,
  fetchDocuments,
  reindexDocument,
  uploadDocument,
} from "@/lib/api";
import { formatDate } from "@/lib/utils";

function formatFileSize(bytes?: number): string {
  if (!bytes || bytes <= 0) return "—";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function getStageBadge(doc: DocumentItem) {
  const stage = doc.processing_stage || doc.status;
  if (doc.status === "indexed" || stage === "indexed") {
    return {
      label: "Indexed successfully",
      className: "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/20",
      icon: CheckCircle2,
    };
  }
  if (doc.status === "failed" || stage === "failed") {
    return {
      label: "Processing failed",
      className: "bg-rose-500/10 text-rose-600 dark:text-rose-400 border-rose-500/20",
      icon: AlertCircle,
    };
  }
  const map: Record<string, string> = {
    uploaded: "Uploaded",
    processing: "Processing",
    text_extracted: "Text extraction completed",
    ocr_required: "OCR required / extracting",
    embedding_in_progress: "Embedding generation in progress",
  };
  return {
    label: map[stage] || "Processing",
    className: "bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/20",
    icon: Loader2,
    spin: true,
  };
}

export default function DocumentLibraryPage() {
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [total, setTotal] = useState(0);
  const [departments, setDepartments] = useState<Array<{ id: number; name: string; name_mr?: string }>>([]);

  // Search & Filters
  const [search, setSearch] = useState("");
  const [departmentId, setDepartmentId] = useState<number | undefined>(undefined);
  const [languageFilter, setLanguageFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [dateFilter, setDateFilter] = useState("");
  const [sortBy, setSortBy] = useState<"created_at" | "name">("created_at");
  const [sortOrder, setSortOrder] = useState<"desc" | "asc">("desc");

  // Upload & Processing States
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [banner, setBanner] = useState<{ type: "success" | "info" | "error"; text: string } | null>(null);
  const [reprocessingIds, setReprocessingIds] = useState<Record<string, boolean>>({});
  const fileInputRef = useRef<HTMLInputElement>(null);

  const loadDocs = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const res = await fetchDocuments({
        search: search || undefined,
        departmentId,
        language: languageFilter || undefined,
        status: statusFilter || undefined,
        dateFrom: dateFilter || undefined,
        dateTo: dateFilter || undefined,
        sortBy,
        sortOrder,
      });
      setDocuments(res.documents);
      setTotal(res.total);
    } catch (e) {
      console.error(e);
    } finally {
      if (!silent) setLoading(false);
    }
  }, [search, departmentId, languageFilter, statusFilter, dateFilter, sortBy, sortOrder]);

  useEffect(() => {
    fetchDashboardStats()
      .then((s) => setDepartments(s.departments || []))
      .catch(() => {});
  }, []);

  useEffect(() => {
    loadDocs();
  }, [loadDocs]);

  // Poll live status while any document is processing
  useEffect(() => {
    const hasActiveProcessing = documents.some((d) => d.status === "processing" || d.status === "uploaded");
    if (!hasActiveProcessing) return;
    const timer = setInterval(() => {
      loadDocs(true);
    }, 2000);
    return () => clearInterval(timer);
  }, [documents, loadDocs]);

  const processUploadFiles = async (files: FileList | File[]) => {
    const pdfs = Array.from(files).filter((f) => f.name.toLowerCase().endsWith(".pdf"));
    if (pdfs.length === 0) {
      setBanner({ type: "error", text: "Please select valid .pdf file(s)." });
      return;
    }

    setUploading(true);
    setBanner(null);
    let lastMsg = "";
    let msgType: "success" | "info" | "error" = "success";

    try {
      for (const file of pdfs) {
        const res = await uploadDocument(file, false);
        if (res.duplicate) {
          msgType = "info";
          lastMsg = `Document already exists in Library as ${res.doc_id} (${res.filename}). Reusing permanent reference.`;
        } else {
          msgType = "success";
          lastMsg = `${res.filename} stored permanently as ${res.doc_id}. Indexing in progress...`;
        }
      }
      setBanner({ type: msgType, text: lastMsg });
      await loadDocs();
    } catch (err: any) {
      setBanner({ type: "error", text: err.message || "Failed to upload PDF." });
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    if (e.dataTransfer.files?.length) {
      processUploadFiles(e.dataTransfer.files);
    }
  };

  const handleReprocess = async (docId: string) => {
    setReprocessingIds((prev) => ({ ...prev, [docId]: true }));
    try {
      await reindexDocument(docId);
      setBanner({ type: "info", text: `Reprocessing initiated for ${docId}.` });
      await loadDocs(true);
    } catch (e: any) {
      setBanner({ type: "error", text: e.message || "Reprocessing failed." });
    } finally {
      setReprocessingIds((prev) => ({ ...prev, [docId]: false }));
    }
  };

  const handleDelete = async (docId: string, filename: string) => {
    if (!confirm(`Delete '${filename}' (${docId}) permanently from Document Library and vector index?`)) {
      return;
    }
    try {
      await deleteDocument(docId);
      setBanner({ type: "info", text: `Deleted ${docId} (${filename}) and removed its vectors from index.` });
      await loadDocs();
    } catch (e: any) {
      setBanner({ type: "error", text: e.message || "Failed to delete document." });
    }
  };

  const langLabel = (code?: string) => {
    if (code === "mr") return "मराठी (MR)";
    if (code === "hi") return "हिन्दी (HI)";
    return "English (EN)";
  };

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 py-8 space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-orange-500/10 text-[#f97316] text-[11px] font-semibold mb-1">
            <FolderOpen size={12} />
            <span>Centralized Persistent Storage</span>
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-foreground">
            Document Library
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Upload PDFs once to store permanently with unique DOC IDs. Available automatically across all current and future conversations.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 self-start sm:self-auto">
          <button
            type="button"
            onClick={() => loadDocs()}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border bg-card hover:bg-muted text-xs font-medium transition-colors"
            title="Refresh Library"
          >
            <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
            <span>Refresh</span>
          </button>

          <Link
            href="/admin/gr-import"
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-orange-500/30 bg-orange-500/10 hover:bg-orange-500/20 text-[#ea580c] dark:text-orange-400 font-semibold text-xs transition-colors"
          >
            <DownloadCloud size={14} />
            <span>Import Live GR</span>
          </Link>

          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            disabled={uploading}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#f97316] hover:bg-[#ea580c] text-white font-semibold text-xs shadow-xs transition-all disabled:opacity-50"
          >
            <UploadCloud size={15} />
            <span>{uploading ? "Uploading..." : "Upload PDF"}</span>
          </button>
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf"
            multiple
            onChange={(e) => e.target.files && processUploadFiles(e.target.files)}
            className="hidden"
          />
        </div>
      </div>

      {/* ── Drag & Drop Upload Zone ── */}
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={handleDrop}
        onClick={() => fileInputRef.current?.click()}
        className={`rounded-2xl border-2 border-dashed p-5 flex flex-col sm:flex-row items-center justify-between gap-4 cursor-pointer transition-all ${
          isDragging
            ? "border-[#f97316] bg-orange-50/70 dark:bg-orange-950/20"
            : "border-slate-200 dark:border-slate-800 bg-card hover:border-[#f97316]/60"
        }`}
      >
        <div className="flex items-center gap-3.5">
          <div className="w-11 h-11 rounded-xl bg-orange-500/10 text-[#f97316] flex items-center justify-center shrink-0">
            <UploadCloud size={22} />
          </div>
          <div>
            <p className="text-xs sm:text-sm font-semibold text-foreground">
              Drag & drop Government Resolution PDF(s) here, or click to browse
            </p>
            <p className="text-[11px] text-muted-foreground">
              Automatic text/OCR extraction, chunking, FAISS vector indexing & permanent DOC-ID assignment (Max 50 MB).
            </p>
          </div>
        </div>
        <span className="text-[11px] font-mono px-2.5 py-1 rounded-lg bg-muted text-muted-foreground shrink-0">
          {total} Document{total === 1 ? "" : "s"} Stored
        </span>
      </div>

      {/* Status Notification */}
      {banner && (
        <div
          className={`p-3.5 rounded-xl border text-xs flex items-center justify-between gap-2 ${
            banner.type === "success"
              ? "bg-emerald-50 dark:bg-emerald-950/30 border-emerald-200 dark:border-emerald-800 text-emerald-700 dark:text-emerald-300"
              : banner.type === "error"
              ? "bg-rose-50 dark:bg-rose-950/30 border-rose-200 dark:border-rose-800 text-rose-700 dark:text-rose-300"
              : "bg-blue-50 dark:bg-blue-950/30 border-blue-200 dark:border-blue-800 text-blue-700 dark:text-blue-300"
          }`}
        >
          <span>{banner.text}</span>
          <button onClick={() => setBanner(null)} className="text-xs underline">
            Dismiss
          </button>
        </div>
      )}

      {/* ── Search, Filter & Sort Toolbar ── */}
      <div className="p-4 rounded-2xl bg-card border space-y-3">
        <div className="grid grid-cols-1 md:grid-cols-12 gap-3">
          <div className="md:col-span-4 relative">
            <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search title, filename, DOC-10001, GR No..."
              className="w-full bg-muted/50 border rounded-xl py-2 pl-9 pr-3 text-xs text-foreground focus:outline-none focus:ring-2 focus:ring-[#f97316]/30"
            />
          </div>

          <div className="md:col-span-2">
            <select
              value={departmentId ?? ""}
              onChange={(e) => setDepartmentId(e.target.value ? Number(e.target.value) : undefined)}
              className="w-full bg-muted/50 border rounded-xl py-2 px-2.5 text-xs text-foreground focus:outline-none"
            >
              <option value="">All Departments</option>
              {departments.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </select>
          </div>

          <div className="md:col-span-2">
            <select
              value={languageFilter}
              onChange={(e) => setLanguageFilter(e.target.value)}
              className="w-full bg-muted/50 border rounded-xl py-2 px-2.5 text-xs text-foreground focus:outline-none"
            >
              <option value="">All Languages</option>
              <option value="mr">Marathi (मराठी)</option>
              <option value="hi">Hindi (हिन्दी)</option>
              <option value="en">English (EN)</option>
            </select>
          </div>

          <div className="md:col-span-2">
            <input
              type="date"
              value={dateFilter}
              onChange={(e) => setDateFilter(e.target.value)}
              className="w-full bg-muted/50 border rounded-xl py-2 px-2.5 text-xs text-foreground focus:outline-none"
              title="Filter by upload date"
            />
          </div>

          <div className="md:col-span-2 flex gap-1.5">
            <select
              value={`${sortBy}:${sortOrder}`}
              onChange={(e) => {
                const [by, ord] = e.target.value.split(":");
                setSortBy(by as "created_at" | "name");
                setSortOrder(ord as "asc" | "desc");
              }}
              className="w-full bg-muted/50 border rounded-xl py-2 px-2 text-xs text-foreground focus:outline-none"
            >
              <option value="created_at:desc">Newest Upload</option>
              <option value="created_at:asc">Oldest Upload</option>
              <option value="name:asc">Name (A-Z)</option>
              <option value="name:desc">Name (Z-A)</option>
            </select>
          </div>
        </div>
      </div>

      {/* ── Documents List ── */}
      {loading && documents.length === 0 ? (
        <div className="text-center py-14 text-xs text-muted-foreground">
          Loading centralized Document Library...
        </div>
      ) : documents.length === 0 ? (
        <div className="text-center py-14 border rounded-2xl bg-card space-y-2">
          <FileText size={32} className="mx-auto text-muted-foreground/50" />
          <h3 className="text-sm font-semibold text-foreground">No documents match your filters</h3>
          <p className="text-xs text-muted-foreground">
            Upload a PDF above or clear your search/filter options.
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {documents.map((doc) => {
            const stageInfo = getStageBadge(doc);
            const StageIcon = stageInfo.icon;
            const isReprocessing = reprocessingIds[doc.doc_id] || false;

            return (
              <div
                key={doc.doc_id}
                className="p-4 sm:p-5 rounded-2xl bg-card border hover:border-slate-300 dark:hover:border-slate-700 transition-all space-y-3 shadow-2xs"
              >
                {/* Row 1: Permanent Doc ID, Title, Filename, Statuses */}
                <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
                  <div className="space-y-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="px-2 py-0.5 rounded-md bg-slate-900 dark:bg-slate-800 text-white font-mono text-[11px] font-bold">
                        {doc.doc_id}
                      </span>
                      <span className="text-[11px] font-semibold uppercase tracking-wider text-[#f97316]">
                        {doc.department?.name || "General Administration"}
                      </span>
                      {doc.gr_number && (
                        <span className="font-mono text-[11px] text-muted-foreground">
                          · {doc.gr_number}
                        </span>
                      )}
                      {doc.ocr_required && (
                        <span className="px-2 py-0.5 rounded-md bg-amber-500/10 text-amber-600 dark:text-amber-400 text-[10px] font-semibold border border-amber-500/20">
                          OCR Recommended / Legacy Font
                        </span>
                      )}
                    </div>

                    <h3 className="font-bold text-sm text-foreground leading-snug">
                      {doc.title_mr || doc.title || doc.filename}
                    </h3>
                    <p className="text-[11px] text-muted-foreground font-mono truncate">
                      File: {doc.filename} {doc.current_version && doc.current_version > 1 ? `(v${doc.current_version})` : ""}
                    </p>
                  </div>

                  {/* Processing & Indexing Status Badges */}
                  <div className="flex flex-wrap sm:flex-col items-start sm:items-end gap-1.5 shrink-0">
                    <span
                      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-[11px] font-semibold ${stageInfo.className}`}
                    >
                      <StageIcon size={12} className={stageInfo.spin ? "animate-spin" : ""} />
                      <span>{stageInfo.label}</span>
                    </span>
                    <span className="text-[10px] text-muted-foreground font-medium">
                      Index: <strong className="text-foreground">{doc.indexing_status || doc.status}</strong> ({doc.total_chunks} chunks)
                    </span>
                  </div>
                </div>

                {/* Error Message if Failed */}
                {doc.status === "failed" && doc.error_message && (
                  <div className="p-2.5 rounded-xl bg-rose-50 dark:bg-rose-950/30 border border-rose-200 dark:border-rose-800 text-xs text-rose-700 dark:text-rose-300 flex items-center justify-between gap-2">
                    <span>Error: {doc.error_message}</span>
                    <button
                      onClick={() => handleReprocess(doc.doc_id)}
                      className="px-2.5 py-1 rounded-lg bg-rose-600 text-white text-[11px] font-semibold hover:bg-rose-700 shrink-0"
                    >
                      Retry Processing
                    </button>
                  </div>
                )}

                {/* Row 2: Rich Metadata & Actions */}
                <div className="flex flex-wrap items-center justify-between pt-3 border-t text-[11px] text-muted-foreground gap-3">
                  <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
                    {doc.publication_date && (
                      <span className="inline-flex items-center gap-1">
                        <Calendar size={12} />
                        Doc Date: {formatDate(doc.publication_date)}
                      </span>
                    )}
                    <span className="inline-flex items-center gap-1">
                      <Clock size={12} />
                      Uploaded: {formatDate(doc.created_at)}
                    </span>
                    <span>{doc.total_pages} Pages</span>
                    <span className="inline-flex items-center gap-1">
                      <Languages size={12} />
                      {langLabel(doc.language)}
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <HardDrive size={12} />
                      {formatFileSize(doc.file_size_bytes)}
                    </span>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <Link
                      href={`/documents/${doc.doc_id}`}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border bg-background hover:bg-muted text-foreground text-xs font-medium transition-colors"
                    >
                      <Eye size={12} />
                      <span>Preview</span>
                    </Link>

                    <Link
                      href={`/summarize?doc=${doc.doc_id}`}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border bg-background hover:bg-muted text-foreground text-xs font-medium transition-colors"
                    >
                      <Sparkles size={12} className="text-amber-500" />
                      <span>Summarize</span>
                    </Link>

                    {doc.status === "indexed" && (
                      <Link
                        href={`/chat?doc=${doc.doc_id}`}
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-[#f97316] hover:bg-[#ea580c] text-white text-xs font-semibold transition-colors"
                      >
                        <MessageSquare size={12} />
                        <span>Chat with Doc</span>
                      </Link>
                    )}

                    <button
                      type="button"
                      onClick={() => handleReprocess(doc.doc_id)}
                      disabled={isReprocessing}
                      className="p-1.5 rounded-lg border bg-background hover:bg-muted text-muted-foreground hover:text-foreground transition-colors"
                      title="Reprocess & Re-index Document"
                    >
                      <RefreshCw size={13} className={isReprocessing ? "animate-spin" : ""} />
                    </button>

                    <button
                      type="button"
                      onClick={() => handleDelete(doc.doc_id, doc.filename)}
                      className="p-1.5 rounded-lg border bg-background hover:bg-rose-50 dark:hover:bg-rose-950/30 text-muted-foreground hover:text-rose-600 transition-colors"
                      title="Delete Document"
                    >
                      <Trash2 size={13} />
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
