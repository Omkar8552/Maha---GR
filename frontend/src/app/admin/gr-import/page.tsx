"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  DownloadCloud,
  Search,
  ExternalLink,
  CheckCircle2,
  Clock,
  ArrowLeft,
  RefreshCw,
  FileText,
  AlertCircle,
  MessageSquare,
} from "lucide-react";
import { MaharashtraEmblem } from "@/components/ui/MaharashtraEmblem";
import { useLanguage } from "@/context/LanguageContext";

interface PortalGR {
  sr_no: number;
  department: string;
  title: string;
  gr_code: string;
  gr_date: string;
  file_size_kb: string;
  pdf_url: string;
  is_indexed: boolean;
  doc_id?: string;
}

export default function GovernmentGRImportPage() {
  const { t } = useLanguage();

  const [grList, setGrList] = useState<PortalGR[]>([]);
  const [loading, setLoading] = useState(true);
  const [keyword, setKeyword] = useState("");
  const [department, setDepartment] = useState("");
  const [importingCodes, setImportingCodes] = useState<Record<string, boolean>>({});
  const [notification, setNotification] = useState<{ type: "success" | "error"; msg: string } | null>(null);

  const fetchPortalGRs = async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (keyword.trim()) params.append("keyword", keyword.trim());
      if (department.trim()) params.append("department", department.trim());

      const res = await fetch(`/api/admin/gr-portal/latest?${params.toString()}`);
      if (!res.ok) throw new Error("Failed to load official portal GRs");
      const data = await res.json();
      setGrList(data.items || []);
    } catch (err: any) {
      console.error(err);
      setNotification({ type: "error", msg: err.message || "Could not fetch official portal GRs" });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchPortalGRs();
  }, []);

  const handleImport = async (item: PortalGR) => {
    setImportingCodes((prev) => ({ ...prev, [item.gr_code]: true }));
    setNotification(null);

    try {
      const res = await fetch("/api/admin/gr-portal/import", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          gr_code: item.gr_code,
          title: item.title,
          department: item.department,
          pdf_url: item.pdf_url,
          gr_date: item.gr_date,
          file_size_kb: item.file_size_kb,
        }),
      });

      const data = await res.json();
      if (!res.ok || data.status === "error") {
        throw new Error(data.message || "Failed to import GR");
      }

      setNotification({
        type: "success",
        msg: `✅ GR ${item.gr_code} successfully imported into database & indexed into FAISS!`,
      });

      // Update state to mark as indexed
      setGrList((prev) =>
        prev.map((gr) =>
          gr.gr_code === item.gr_code
            ? { ...gr, is_indexed: true, doc_id: data.doc_id || item.gr_code }
            : gr
        )
      );
    } catch (err: any) {
      setNotification({ type: "error", msg: err.message || "Import failed" });
    } finally {
      setImportingCodes((prev) => ({ ...prev, [item.gr_code]: false }));
    }
  };

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 py-6 space-y-6">
      {/* ── Top Header Bar ── */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-slate-200 dark:border-slate-800">
        <div className="flex items-center gap-3">
          <Link
            href="/chat"
            className="p-2 rounded-lg border border-slate-200 dark:border-slate-800 hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-500 hover:text-slate-800 dark:hover:text-white transition-colors"
            title="Back to Chat"
          >
            <ArrowLeft size={16} />
          </Link>
          <MaharashtraEmblem size={36} />
          <div>
            <h1 className="text-lg sm:text-xl font-bold tracking-tight text-slate-900 dark:text-white">
              {t.gr_import_title}
            </h1>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              {t.gr_import_desc}
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={fetchPortalGRs}
          disabled={loading}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs font-semibold hover:bg-slate-50 dark:hover:bg-slate-700 transition-colors shadow-2xs"
        >
          <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
          <span>Refresh Live Portal</span>
        </button>
      </div>

      {/* ── Search & Filter Controls ── */}
      <div className="grid grid-cols-1 sm:grid-cols-12 gap-3 bg-white dark:bg-[#0f172a] p-3.5 rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs">
        <div className="sm:col-span-5 relative flex items-center">
          <Search size={15} className="absolute left-3 text-slate-400" />
          <input
            type="text"
            value={keyword}
            onChange={(e) => setKeyword(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && fetchPortalGRs()}
            placeholder={t.filter_keyword}
            className="w-full pl-8 pr-3 py-2 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700 text-xs sm:text-sm text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:border-[#f97316]"
          />
        </div>

        <div className="sm:col-span-5">
          <input
            type="text"
            value={department}
            onChange={(e) => setDepartment(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && fetchPortalGRs()}
            placeholder="Department (e.g. नगर विकास, शालेय शिक्षण...)"
            className="w-full px-3 py-2 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700 text-xs sm:text-sm text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:border-[#f97316]"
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

      {/* Notification Toast */}
      {notification && (
        <div
          className={`p-3 rounded-xl border text-xs sm:text-sm flex items-center gap-2 ${
            notification.type === "success"
              ? "bg-emerald-50 dark:bg-emerald-950/40 border-emerald-200 text-emerald-800 dark:text-emerald-300"
              : "bg-red-50 dark:bg-red-950/40 border-red-200 text-red-800 dark:text-red-300"
          }`}
        >
          {notification.type === "success" ? <CheckCircle2 size={16} /> : <AlertCircle size={16} />}
          <span>{notification.msg}</span>
        </div>
      )}

      {/* ── Official GRs Table ── */}
      <div className="bg-white dark:bg-[#0f172a] rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs overflow-hidden">
        {loading ? (
          <div className="p-12 text-center space-y-3">
            <RefreshCw size={24} className="animate-spin text-[#f97316] mx-auto" />
            <p className="text-xs text-slate-500">Connecting to official portal...</p>
          </div>
        ) : grList.length === 0 ? (
          <div className="p-12 text-center text-xs text-slate-400">
            No Government Resolutions found matching filters.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs sm:text-sm">
              <thead>
                <tr className="bg-slate-50 dark:bg-slate-800/60 border-b border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 font-semibold">
                  <th className="py-3 px-3 w-12 text-center">#</th>
                  <th className="py-3 px-3 w-48">{t.department}</th>
                  <th className="py-3 px-3">Subject / Title</th>
                  <th className="py-3 px-3 w-36">{t.gr_code}</th>
                  <th className="py-3 px-3 w-28">{t.gr_date}</th>
                  <th className="py-3 px-3 w-40 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                {grList.map((item, idx) => {
                  const isImporting = importingCodes[item.gr_code] || false;
                  return (
                    <tr
                      key={item.gr_code || idx}
                      className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40 transition-colors"
                    >
                      <td className="py-3 px-3 text-center text-slate-400 font-mono text-xs">
                        {idx + 1}
                      </td>
                      <td className="py-3 px-3 font-medium text-slate-800 dark:text-slate-200">
                        {item.department}
                      </td>
                      <td className="py-3 px-3 text-slate-700 dark:text-slate-300 leading-relaxed">
                        <div className="line-clamp-2">{item.title}</div>
                        <div className="flex items-center gap-2 pt-1 text-[11px] text-slate-400">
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
                        </div>
                      </td>
                      <td className="py-3 px-3 font-mono text-xs text-slate-600 dark:text-slate-400">
                        {item.gr_code}
                      </td>
                      <td className="py-3 px-3 text-slate-500 whitespace-nowrap">
                        {item.gr_date}
                      </td>
                      <td className="py-3 px-3 text-right">
                        {item.is_indexed ? (
                          <div className="inline-flex items-center gap-1.5">
                            <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 text-emerald-700 dark:text-emerald-400 font-medium text-xs">
                              <CheckCircle2 size={12} />
                              <span>{t.already_indexed}</span>
                            </span>
                            <Link
                              href={`/chat?doc=${item.doc_id || item.gr_code}`}
                              className="p-1 rounded-md text-slate-400 hover:text-[#f97316] transition-colors"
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
                            <DownloadCloud size={13} className={isImporting ? "animate-bounce" : ""} />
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
