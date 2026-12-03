"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  DownloadCloud,
  Search,
  ExternalLink,
  CheckCircle2,
  ArrowLeft,
  RefreshCw,
  AlertCircle,
  MessageSquare,
  FolderOpen,
  CheckSquare,
  Square,
  Loader2,
  Wifi,
  WifiOff,
} from "lucide-react";
import { MaharashtraEmblem } from "@/components/ui/MaharashtraEmblem";
import { useLanguage } from "@/context/LanguageContext";
import { apiFetch } from "@/lib/api";

interface PortalGR {
  sr_no: number;
  department: string;
  title: string;
  gr_code: string;
  gr_date: string;
  file_size_kb: string;
  pdf_url: string;
  language?: string;
  is_indexed: boolean;
  doc_id?: string;
  existing_status?: string;
}

interface BatchProgress {
  running: boolean;
  total: number;
  completed: number;
  succeeded: number;
  skipped: number;
  failed: number;
  currentCode: string;
  currentStage: string;
  errors: Array<{ gr_code: string; message: string }>;
}

export default function GovernmentGRImportPage() {
  const { t } = useLanguage();

  const [grList, setGrList] = useState<PortalGR[]>([]);
  const [portalSource, setPortalSource] = useState<"live" | "offline_fallback">("live");
  const [portalError, setPortalError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [keyword, setKeyword] = useState("");
  const [department, setDepartment] = useState("");
  const [selectedCodes, setSelectedCodes] = useState<string[]>([]);
  const [importingCodes, setImportingCodes] = useState<Record<string, boolean>>({});
  const [rowErrors, setRowErrors] = useState<Record<string, string>>({});
  const [notification, setNotification] = useState<{
    type: "success" | "error" | "info";
    msg: string;
  } | null>(null);
  const [batchProgress, setBatchProgress] = useState<BatchProgress | null>(null);

  const fetchPortalGRs = async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (keyword.trim()) params.append("keyword", keyword.trim());
      if (department.trim()) params.append("department", department.trim());

      const res = await apiFetch(`/api/admin/gr-portal/latest?${params.toString()}`);
      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || "Failed to load official portal GRs");
      }
      const data = await res.json();
      setGrList(data.items || []);
      setPortalSource(data.source || "live");
      setPortalError(data.portal_error || null);
      setSelectedCodes([]);
    } catch (err: any) {
      console.error(err);
      setNotification({
        type: "error",
        msg: err.message || "Could not fetch official portal GRs",
      });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchPortalGRs();
  }, []);

  const toggleSelect = (grCode: string) => {
    setSelectedCodes((prev) =>
      prev.includes(grCode) ? prev.filter((c) => c !== grCode) : [...prev, grCode]
    );
  };

  const unindexedItems = grList.filter((item) => !item.is_indexed);
  const allUnindexedSelected =
    unindexedItems.length > 0 && unindexedItems.every((i) => selectedCodes.includes(i.gr_code));

  const toggleSelectAllUnindexed = () => {
    if (allUnindexedSelected) {
      setSelectedCodes([]);
    } else {
      setSelectedCodes(unindexedItems.map((i) => i.gr_code));
    }
  };

  const handleImport = async (item: PortalGR) => {
    setImportingCodes((prev) => ({ ...prev, [item.gr_code]: true }));
    setRowErrors((prev) => {
      const next = { ...prev };
      delete next[item.gr_code];
      return next;
    });
    setNotification(null);

    try {
      const res = await apiFetch("/api/admin/gr-portal/import", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          gr_code: item.gr_code,
          title: item.title,
          department: item.department,
          pdf_url: item.pdf_url,
          gr_date: item.gr_date,
          file_size_kb: item.file_size_kb,
          language: item.language || "mr",
        }),
      });

      const data = await res.json();
      if (!res.ok || data.status === "error") {
        throw new Error(data.message || data.detail || "Failed to import GR");
      }

      if (data.status === "already_indexed") {
        setNotification({
          type: "info",
          msg: data.message || `GR ${item.gr_code} is already indexed as ${data.doc_id}.`,
        });
      } else {
        setNotification({
          type: "success",
          msg: data.message || `GR ${item.gr_code} imported & indexed as ${data.doc_id}!`,
        });
      }

      setGrList((prev) =>
        prev.map((gr) =>
          gr.gr_code === item.gr_code
            ? { ...gr, is_indexed: true, doc_id: data.doc_id || gr.doc_id, existing_status: "indexed" }
            : gr
        )
      );
      setSelectedCodes((prev) => prev.filter((c) => c !== item.gr_code));
      if (typeof window !== "undefined") {
        window.dispatchEvent(new Event("gr-documents-updated"));
      }
    } catch (err: any) {
      const errMsg = err.message || "Import failed";
      setRowErrors((prev) => ({ ...prev, [item.gr_code]: errMsg }));
      setNotification({ type: "error", msg: `GR ${item.gr_code}: ${errMsg}` });
    } finally {
      setImportingCodes((prev) => ({ ...prev, [item.gr_code]: false }));
    }
  };

  const handleBatchImport = async () => {
    const selectedItems = grList.filter((g) => selectedCodes.includes(g.gr_code));
    if (selectedItems.length === 0) return;

    setNotification(null);
    setBatchProgress({
      running: true,
      total: selectedItems.length,
      completed: 0,
      succeeded: 0,
      skipped: 0,
      failed: 0,
      currentCode: selectedItems[0].gr_code,
      currentStage: "Initializing batch import...",
      errors: [],
    });

    const importingMap: Record<string, boolean> = {};
    selectedItems.forEach((i) => {
      importingMap[i.gr_code] = true;
    });
    setImportingCodes((prev) => ({ ...prev, ...importingMap }));

    try {
      const res = await apiFetch("/api/admin/gr-portal/import-batch", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          items: selectedItems.map((i) => ({
            gr_code: i.gr_code,
            title: i.title,
            department: i.department,
            pdf_url: i.pdf_url,
            gr_date: i.gr_date,
            file_size_kb: i.file_size_kb,
            language: i.language || "mr",
          })),
        }),
      });

      if (!res.ok || !res.body) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Batch import request failed");
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const events = buffer.split("\n\n");
        buffer = events.pop() || "";

        for (const evStr of events) {
          if (!evStr.startsWith("data:")) continue;
          const payload = evStr.replace(/^data:\s*/, "").trim();
          if (payload === "[DONE]") break;

          try {
            const ev = JSON.parse(payload);
            if (ev.type === "item_start") {
              setBatchProgress((prev) =>
                prev
                  ? {
                      ...prev,
                      currentCode: ev.gr_code,
                      currentStage: `Processing (${ev.index}/${ev.total}): ${ev.gr_code}`,
                    }
                  : prev
              );
            } else if (ev.type === "item_stage") {
              setBatchProgress((prev) =>
                prev ? { ...prev, currentCode: ev.gr_code, currentStage: ev.message } : prev
              );
            } else if (ev.type === "item_done") {
              const r = ev.result || {};
              setImportingCodes((prev) => ({ ...prev, [ev.gr_code]: false }));
              if (r.status === "success" || r.status === "already_indexed") {
                setGrList((prev) =>
                  prev.map((gr) =>
                    gr.gr_code === ev.gr_code
                      ? { ...gr, is_indexed: true, doc_id: r.doc_id || gr.doc_id, existing_status: "indexed" }
                      : gr
                  )
                );
                setSelectedCodes((prev) => prev.filter((c) => c !== ev.gr_code));
              } else {
                setRowErrors((prev) => ({
                  ...prev,
                  [ev.gr_code]: r.message || "Import failed",
                }));
              }
              setBatchProgress((prev) =>
                prev
                  ? {
                      ...prev,
                      completed: ev.index,
                      succeeded: ev.succeeded,
                      skipped: ev.skipped,
                      failed: ev.failed,
                      errors:
                        r.status === "error"
                          ? [...prev.errors, { gr_code: ev.gr_code, message: r.message || "Failed" }]
                          : prev.errors,
                    }
                  : prev
              );
            } else if (ev.type === "batch_complete") {
              setBatchProgress((prev) =>
                prev
                  ? {
                      ...prev,
                      running: false,
                      completed: ev.total,
                      succeeded: ev.succeeded,
                      skipped: ev.skipped,
                      failed: ev.failed,
                      currentStage: "Batch import completed.",
                    }
                  : prev
              );
              setNotification({
                type: ev.failed > 0 && ev.succeeded === 0 ? "error" : "success",
                msg: `Import finished: ${ev.succeeded} imported, ${ev.skipped} already indexed, ${ev.failed} failed.`,
              });
              if (typeof window !== "undefined") {
                window.dispatchEvent(new Event("gr-documents-updated"));
              }
            }
          } catch {}
        }
      }
    } catch (err: any) {
      setBatchProgress((prev) =>
        prev ? { ...prev, running: false, currentStage: err.message || "Batch failed" } : null
      );
      setNotification({ type: "error", msg: err.message || "Batch import failed" });
    } finally {
      setImportingCodes({});
    }
  };

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 py-6 space-y-6">
      {/* ── Top Header Bar ── */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-border">
        <div className="flex items-center gap-3">
          <Link
            href="/chat"
            className="p-2 rounded-lg border border-border bg-card hover:bg-muted text-muted-foreground hover:text-foreground transition-colors"
            title="Back to Chat"
          >
            <ArrowLeft size={16} />
          </Link>
          <MaharashtraEmblem size={36} />
          <div>
            <h1 className="text-lg sm:text-xl font-bold tracking-tight text-foreground">
              {t.gr_import_title}
            </h1>
            <p className="text-xs text-muted-foreground">{t.gr_import_desc}</p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-semibold border ${
              portalSource === "live"
                ? "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/20"
                : "bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/20"
            }`}
          >
            {portalSource === "live" ? <Wifi size={12} /> : <WifiOff size={12} />}
            <span>{portalSource === "live" ? "Live Portal Connected" : "Offline Fallback Cache"}</span>
          </span>

          <Link
            href="/documents"
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-border bg-card text-xs font-semibold text-foreground hover:bg-muted transition-colors"
          >
            <FolderOpen size={14} className="text-[#f97316]" />
            <span>Document Library</span>
          </Link>

          <button
            type="button"
            onClick={fetchPortalGRs}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-border bg-card text-xs font-semibold text-foreground hover:bg-muted transition-colors shadow-2xs"
          >
            <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
            <span>Refresh Live Portal</span>
          </button>
        </div>
      </div>

      {/* Portal Warning Banner if offline fallback */}
      {portalError && (
        <div className="p-3 rounded-xl border border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-300 text-xs flex items-start gap-2">
          <AlertCircle size={15} className="shrink-0 mt-0.5" />
          <div>
            <strong>Live Portal Warning:</strong> {portalError}. Showing cached official GR entries — PDF downloads require active internet access to{" "}
            <code>gr.maharashtra.gov.in</code>.
          </div>
        </div>
      )}

      {/* ── Search & Filter Controls ── */}
      <div className="grid grid-cols-1 sm:grid-cols-12 gap-3 bg-card p-3.5 rounded-xl border border-border shadow-xs">
        <div className="sm:col-span-5 relative flex items-center">
          <Search size={15} className="absolute left-3 text-muted-foreground" />
          <input
            type="text"
            value={keyword}
            onChange={(e) => setKeyword(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && fetchPortalGRs()}
            placeholder={t.filter_keyword}
            className="w-full pl-8 pr-3 py-2 rounded-lg bg-muted/60 border border-border text-xs sm:text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:border-[#f97316]"
          />
        </div>

        <div className="sm:col-span-5">
          <input
            type="text"
            value={department}
            onChange={(e) => setDepartment(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && fetchPortalGRs()}
            placeholder="Department (e.g. सामान्य प्रशासन, कृषी, सहकार...)"
            className="w-full px-3 py-2 rounded-lg bg-muted/60 border border-border text-xs sm:text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:border-[#f97316]"
          />
        </div>

        <div className="sm:col-span-2">
          <button
            type="button"
            onClick={fetchPortalGRs}
            className="w-full h-full py-2 px-3 rounded-lg bg-[#f97316] hover:bg-[#ea580c] text-white font-semibold text-xs sm:text-sm transition-all shadow-xs"
          >
            {t.search_portal}
          </button>
        </div>
      </div>

      {/* ── Batch Selection & Progress Bar ── */}
      {grList.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 bg-card px-4 py-3 rounded-xl border border-border">
          <div className="flex items-center gap-3 text-xs">
            <button
              type="button"
              onClick={toggleSelectAllUnindexed}
              disabled={unindexedItems.length === 0}
              className="inline-flex items-center gap-2 font-semibold text-foreground hover:text-[#f97316] disabled:opacity-40 transition-colors"
            >
              {allUnindexedSelected ? (
                <CheckSquare size={16} className="text-[#f97316]" />
              ) : (
                <Square size={16} className="text-muted-foreground" />
              )}
              <span>Select All Pending ({unindexedItems.length})</span>
            </button>
            {selectedCodes.length > 0 && (
              <span className="text-muted-foreground">
                · <strong>{selectedCodes.length}</strong> selected
              </span>
            )}
          </div>

          <button
            type="button"
            onClick={handleBatchImport}
            disabled={selectedCodes.length === 0 || Boolean(batchProgress?.running)}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-[#f97316] hover:bg-[#ea580c] text-white font-semibold text-xs transition-all shadow-xs disabled:opacity-40"
          >
            {batchProgress?.running ? (
              <Loader2 size={14} className="animate-spin" />
            ) : (
              <DownloadCloud size={14} />
            )}
            <span>
              {batchProgress?.running
                ? `Importing (${batchProgress.completed}/${batchProgress.total})...`
                : `Import Selected (${selectedCodes.length})`}
            </span>
          </button>
        </div>
      )}

      {/* Real-time Batch Progress Panel */}
      {batchProgress && (
        <div className="p-4 rounded-xl border border-border bg-card space-y-2.5 shadow-xs">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex items-center gap-2 font-semibold text-foreground">
              {batchProgress.running ? (
                <Loader2 size={15} className="animate-spin text-[#f97316]" />
              ) : (
                <CheckCircle2 size={15} className="text-emerald-500" />
              )}
              <span>{batchProgress.currentStage}</span>
            </div>
            <div className="flex items-center gap-3 font-mono text-[11px]">
              <span className="text-emerald-600 dark:text-emerald-400">
                Imported: {batchProgress.succeeded}
              </span>
              <span className="text-blue-600 dark:text-blue-400">
                Skipped: {batchProgress.skipped}
              </span>
              <span className="text-rose-600 dark:text-rose-400">
                Failed: {batchProgress.failed}
              </span>
            </div>
          </div>

          <div className="w-full h-2 rounded-full bg-muted overflow-hidden">
            <div
              className="h-full bg-[#f97316] transition-all duration-300"
              style={{
                width: `${
                  batchProgress.total > 0
                    ? Math.round((batchProgress.completed / batchProgress.total) * 100)
                    : 0
                }%`,
              }}
            />
          </div>
        </div>
      )}

      {/* Notification Toast */}
      {notification && (
        <div
          className={`p-3 rounded-xl border text-xs sm:text-sm flex items-center justify-between gap-2 ${
            notification.type === "success"
              ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-700 dark:text-emerald-300"
              : notification.type === "info"
              ? "bg-blue-500/10 border-blue-500/30 text-blue-700 dark:text-blue-300"
              : "bg-rose-500/10 border-rose-500/30 text-rose-700 dark:text-rose-300"
          }`}
        >
          <div className="flex items-center gap-2">
            {notification.type === "error" ? <AlertCircle size={16} /> : <CheckCircle2 size={16} />}
            <span>{notification.msg}</span>
          </div>
          {notification.type === "success" && (
            <Link href="/documents" className="text-xs font-bold underline shrink-0">
              Open Document Library →
            </Link>
          )}
        </div>
      )}

      {/* ── Official GRs Table ── */}
      <div className="bg-card rounded-xl border border-border shadow-xs overflow-hidden">
        {loading ? (
          <div className="p-12 text-center space-y-3">
            <RefreshCw size={24} className="animate-spin text-[#f97316] mx-auto" />
            <p className="text-xs text-muted-foreground">
              Connecting to official Maharashtra GR portal...
            </p>
          </div>
        ) : grList.length === 0 ? (
          <div className="p-12 text-center text-xs text-muted-foreground">
            No Government Resolutions found matching filters.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs sm:text-sm">
              <thead>
                <tr className="bg-muted/60 border-b border-border text-muted-foreground font-semibold">
                  <th className="py-3 px-3 w-10 text-center"></th>
                  <th className="py-3 px-2 w-10 text-center">#</th>
                  <th className="py-3 px-3 w-44">{t.department}</th>
                  <th className="py-3 px-3">Subject / Title</th>
                  <th className="py-3 px-3 w-40">{t.gr_code}</th>
                  <th className="py-3 px-3 w-28">{t.gr_date}</th>
                  <th className="py-3 px-3 w-44 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {grList.map((item, idx) => {
                  const isImporting = importingCodes[item.gr_code] || false;
                  const isChecked = selectedCodes.includes(item.gr_code);
                  const rowErr = rowErrors[item.gr_code];
                  return (
                    <tr key={item.gr_code || idx} className="hover:bg-muted/40 transition-colors">
                      <td className="py-3 px-3 text-center">
                        <button
                          type="button"
                          onClick={() => toggleSelect(item.gr_code)}
                          disabled={item.is_indexed || isImporting}
                          className="text-muted-foreground hover:text-[#f97316] disabled:opacity-30"
                          title={item.is_indexed ? "Already indexed" : "Select GR for batch import"}
                        >
                          {isChecked ? (
                            <CheckSquare size={15} className="text-[#f97316]" />
                          ) : (
                            <Square size={15} />
                          )}
                        </button>
                      </td>
                      <td className="py-3 px-2 text-center text-muted-foreground font-mono text-xs">
                        {idx + 1}
                      </td>
                      <td className="py-3 px-3 font-medium text-foreground">
                        <div>{item.department}</div>
                        <span className="inline-block mt-1 px-1.5 py-0.5 rounded bg-muted text-[10px] font-semibold text-muted-foreground uppercase">
                          {item.language === "en" ? "English" : item.language === "hi" ? "Hindi" : "मराठी"}
                        </span>
                      </td>
                      <td className="py-3 px-3 text-foreground/90 leading-relaxed">
                        <div className="line-clamp-2">{item.title}</div>
                        <div className="flex flex-wrap items-center gap-2 pt-1 text-[11px] text-muted-foreground">
                          <span>Size: {item.file_size_kb} KB</span>
                          <span>•</span>
                          <a
                            href={item.pdf_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex items-center gap-1 text-[#f97316] hover:underline"
                          >
                            <ExternalLink size={11} />
                            <span>{t.view_pdf}</span>
                          </a>
                          {item.existing_status === "failed" && !rowErr && (
                            <span className="text-amber-600 dark:text-amber-400 font-medium">
                              (Previous import failed — click Import to retry)
                            </span>
                          )}
                        </div>
                        {rowErr && (
                          <div className="mt-1.5 text-[11px] text-rose-600 dark:text-rose-400 flex items-center gap-1">
                            <AlertCircle size={12} className="shrink-0" />
                            <span>{rowErr}</span>
                          </div>
                        )}
                      </td>
                      <td className="py-3 px-3 font-mono text-xs text-muted-foreground">
                        <div>{item.gr_code}</div>
                        {item.doc_id && (
                          <span className="text-[10px] font-bold text-[#f97316]">{item.doc_id}</span>
                        )}
                      </td>
                      <td className="py-3 px-3 text-muted-foreground whitespace-nowrap">
                        {item.gr_date}
                      </td>
                      <td className="py-3 px-3 text-right">
                        {item.is_indexed ? (
                          <div className="inline-flex items-center gap-1.5">
                            <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-emerald-500/10 border border-emerald-500/30 text-emerald-700 dark:text-emerald-400 font-medium text-xs">
                              <CheckCircle2 size={12} />
                              <span>{t.already_indexed}</span>
                            </span>
                            <Link
                              href={`/chat?doc=${item.doc_id || item.gr_code}`}
                              className="p-1.5 rounded-md text-muted-foreground hover:text-[#f97316] hover:bg-muted transition-colors"
                              title="Ask questions about this GR in Chat"
                            >
                              <MessageSquare size={15} />
                            </Link>
                          </div>
                        ) : (
                          <button
                            type="button"
                            onClick={() => handleImport(item)}
                            disabled={isImporting}
                            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#f97316] hover:bg-[#ea580c] text-white font-medium text-xs transition-all shadow-2xs disabled:opacity-60"
                          >
                            {isImporting ? (
                              <Loader2 size={13} className="animate-spin" />
                            ) : (
                              <DownloadCloud size={13} />
                            )}
                            <span>{isImporting ? t.importing : t.import_to_db}</span>
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
