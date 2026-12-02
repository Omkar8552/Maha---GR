"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  MessageSquare,
  Plus,
  Settings,
  HelpCircle,
  LogOut,
  Trash2,
  DownloadCloud,
  FolderOpen,
  Search,
  Pencil,
  BookOpen,
  X,
} from "lucide-react";
import { MaharashtraEmblem } from "@/components/ui/MaharashtraEmblem";
import { useLanguage } from "@/context/LanguageContext";
import {
  Conversation,
  fetchConversations,
  deleteConversation,
  renameConversation,
} from "@/lib/api";

interface SidebarProps {
  collapsed?: boolean;
  mobileOpen?: boolean;
  onCloseMobile?: () => void;
}

export function Sidebar({
  collapsed = false,
  mobileOpen = false,
  onCloseMobile,
}: SidebarProps) {
  const router = useRouter();
  const pathname = usePathname();
  const { t } = useLanguage();

  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [helpOpen, setHelpOpen] = useState(false);

  const loadConversations = () => {
    fetchConversations()
      .then((data) => setConversations(Array.isArray(data) ? data : []))
      .catch((err) => console.error("Error loading conversations:", err));
  };

  useEffect(() => {
    loadConversations();
    const onRefresh = () => loadConversations();
    window.addEventListener("gr-conversations-updated", onRefresh);
    return () => window.removeEventListener("gr-conversations-updated", onRefresh);
  }, [pathname]);

  const handleDelete = async (e: React.MouseEvent, id: string) => {
    e.stopPropagation();
    e.preventDefault();
    if (confirm("Delete this conversation?")) {
      try {
        await deleteConversation(id);
        setConversations((prev) => prev.filter((c) => c.conversation_id !== id));
        if (pathname.includes(id)) {
          router.push("/chat");
        }
      } catch (err) {
        console.error(err);
      }
    }
  };

  const handleRename = async (e: React.MouseEvent, conv: Conversation) => {
    e.stopPropagation();
    e.preventDefault();
    const newTitle = prompt("Rename conversation:", conv.title || "");
    if (!newTitle || !newTitle.trim() || newTitle.trim() === conv.title) return;
    try {
      const updated = await renameConversation(conv.conversation_id, newTitle.trim());
      setConversations((prev) =>
        prev.map((c) =>
          c.conversation_id === conv.conversation_id ? { ...c, title: updated.title } : c
        )
      );
    } catch (err) {
      console.error("Failed to rename conversation:", err);
    }
  };

  const handleLogout = () => {
    if (typeof window !== "undefined") {
      localStorage.removeItem("gr_sarthi_auth");
    }
    router.push("/login");
  };

  // Group conversations cleanly by date
  const now = new Date();
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const oneDay = 24 * 60 * 60 * 1000;

  const filtered = conversations.filter((c) =>
    (c.title || "New Consultation").toLowerCase().includes(searchQuery.toLowerCase())
  );

  const todayList: Conversation[] = [];
  const yesterdayList: Conversation[] = [];
  const pastList: Conversation[] = [];

  filtered.forEach((conv) => {
    const dt = conv.updated_at || conv.created_at;
    const ts = dt ? new Date(dt).getTime() : startOfToday;
    if (ts >= startOfToday) {
      todayList.push(conv);
    } else if (ts >= startOfToday - oneDay) {
      yesterdayList.push(conv);
    } else {
      pastList.push(conv);
    }
  });

  const renderGroup = (label: string, items: Conversation[]) => {
    if (items.length === 0) return null;
    return (
      <div className="space-y-1">
        <span className="text-[11px] font-semibold text-slate-500 block px-2">
          {label}
        </span>
        {items.map((item) => (
          <Link
            key={item.conversation_id}
            href={`/chat/${item.conversation_id}`}
            onClick={onCloseMobile}
            className={`group flex items-center justify-between px-2.5 py-2 rounded-lg transition-colors ${
              pathname === `/chat/${item.conversation_id}`
                ? "bg-slate-800/90 text-white font-medium"
                : "text-slate-300 hover:bg-slate-800/50 hover:text-white"
            }`}
          >
            <div className="flex items-center gap-2.5 min-w-0">
              <MessageSquare size={14} className="text-slate-400 group-hover:text-slate-200 shrink-0" />
              <span className="truncate">{item.title || "New Consultation"}</span>
            </div>
            <div className="flex items-center gap-0.5 opacity-0 group-hover:opacity-100 transition-opacity shrink-0">
              <button
                type="button"
                onClick={(e) => handleRename(e, item)}
                className="p-1 hover:text-orange-400 transition-colors"
                title="Rename conversation"
              >
                <Pencil size={11} />
              </button>
              <button
                type="button"
                onClick={(e) => handleDelete(e, item.conversation_id)}
                className="p-1 hover:text-red-400 transition-colors"
                title="Delete conversation"
              >
                <Trash2 size={11} />
              </button>
            </div>
          </Link>
        ))}
      </div>
    );
  };

  if (collapsed && !mobileOpen) {
    return (
      <aside className="hidden md:flex w-16 bg-[#0c1322] border-r border-slate-800/80 flex-col justify-between items-center py-4 text-slate-300 transition-all select-none shrink-0">
        <div className="space-y-4 flex flex-col items-center">
          <MaharashtraEmblem size={32} />
          <button
            type="button"
            onClick={() => router.push("/chat")}
            className="w-10 h-10 rounded-xl bg-[#f97316] text-white flex items-center justify-center hover:bg-[#ea580c] transition-all"
            title={t.new_chat}
          >
            <Plus size={18} />
          </button>
          <Link
            href="/documents"
            className="p-2.5 rounded-lg text-slate-300 hover:text-white hover:bg-slate-800/60 transition-colors"
            title="Document Library"
          >
            <FolderOpen size={18} />
          </Link>
          <Link
            href="/summarize"
            className="p-2.5 rounded-lg text-slate-300 hover:text-white hover:bg-slate-800/60 transition-colors"
            title="GR Summarizer"
          >
            <BookOpen size={18} />
          </Link>
        </div>
        <div className="space-y-3">
          <Link
            href="/admin/gr-import"
            className="p-2.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800/50 block transition-colors"
            title={t.gr_import_title}
          >
            <DownloadCloud size={18} />
          </Link>
          <Link
            href="/profile"
            className="p-2.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800/50 block transition-colors"
            title={t.settings}
          >
            <Settings size={18} />
          </Link>
          <button
            type="button"
            onClick={handleLogout}
            className="p-2.5 rounded-lg text-slate-400 hover:text-red-400 hover:bg-slate-800/50 block transition-colors"
            title={t.logout}
          >
            <LogOut size={18} />
          </button>
        </div>
      </aside>
    );
  }

  return (
    <>
      {/* Mobile Backdrop */}
      {mobileOpen && (
        <div
          className="fixed inset-0 bg-black/50 z-40 md:hidden"
          onClick={onCloseMobile}
        />
      )}

      <aside
        className={`${
          mobileOpen
            ? "fixed inset-y-0 left-0 z-50 flex"
            : "hidden md:flex"
        } w-64 sm:w-72 bg-[#0c1322] border-r border-slate-800/80 flex-col justify-between h-screen text-slate-300 shrink-0 transition-all select-none`}
      >
        {/* ── Top Header & Primary Actions ── */}
        <div className="p-4 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-3 min-w-0">
              <MaharashtraEmblem size={36} />
              <div className="min-w-0">
                <h2 className="text-base font-bold text-white tracking-tight leading-tight truncate">
                  {t.app_title}
                </h2>
                <p className="text-[11px] text-slate-400 truncate">
                  {t.app_subtitle}
                </p>
              </div>
            </div>
            {mobileOpen && (
              <button
                type="button"
                onClick={onCloseMobile}
                className="md:hidden p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800"
              >
                <X size={16} />
              </button>
            )}
          </div>

          <button
            type="button"
            onClick={() => {
              onCloseMobile?.();
              router.push("/chat");
            }}
            className="w-full py-2.5 px-4 rounded-xl bg-[#f97316] hover:bg-[#ea580c] text-white font-semibold text-sm flex items-center justify-center gap-2 shadow-xs transition-all active:scale-[0.99]"
          >
            <Plus size={18} strokeWidth={2.5} />
            <span>{t.new_chat}</span>
          </button>

          <div className="space-y-1 pt-1">
            <Link
              href="/documents"
              onClick={onCloseMobile}
              className={`flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs font-semibold transition-colors ${
                pathname.startsWith("/documents")
                  ? "bg-slate-800 text-orange-400 border border-slate-700"
                  : "text-slate-200 hover:bg-slate-800/60 hover:text-white border border-transparent"
              }`}
            >
              <FolderOpen size={15} className="text-[#f97316] shrink-0" />
              <span className="truncate">Document Library</span>
            </Link>

            <Link
              href="/summarize"
              onClick={onCloseMobile}
              className={`flex items-center gap-2.5 px-3 py-1.5 rounded-xl text-xs font-medium transition-colors ${
                pathname === "/summarize"
                  ? "bg-slate-800 text-orange-400"
                  : "text-slate-300 hover:bg-slate-800/50 hover:text-white"
              }`}
            >
              <BookOpen size={14} className="text-slate-400 shrink-0" />
              <span className="truncate">GR Summarizer</span>
            </Link>

            <Link
              href="/admin/gr-import"
              onClick={onCloseMobile}
              className={`flex items-center gap-2.5 px-3 py-1.5 rounded-xl text-xs font-medium transition-colors ${
                pathname === "/admin/gr-import"
                  ? "bg-slate-800 text-orange-400"
                  : "text-slate-300 hover:bg-slate-800/50 hover:text-white"
              }`}
            >
              <DownloadCloud size={14} className="text-slate-400 shrink-0" />
              <span className="truncate">{t.gr_import_title}</span>
            </Link>
          </div>

          <div className="relative flex items-center pt-1">
            <Search size={14} className="absolute left-3 text-slate-500" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search conversations..."
              className="w-full pl-8 pr-3 py-1.5 rounded-lg bg-[#141d33] border border-slate-800 text-xs text-slate-200 placeholder:text-slate-500 focus:outline-none focus:border-slate-700"
            />
          </div>
        </div>

        {/* ── Chat History ── */}
        <div className="flex-1 overflow-y-auto px-3 space-y-4 text-xs">
          <span className="text-[11px] font-bold text-slate-400/90 tracking-wider uppercase block px-2">
            {t.chat_history}
          </span>

          {filtered.length === 0 ? (
            <p className="px-2 text-[11px] text-slate-500">
              No conversations yet. Start a new chat above.
            </p>
          ) : (
            <>
              {renderGroup(t.today, todayList)}
              {renderGroup(t.yesterday, yesterdayList)}
              {renderGroup(t.previous_7_days, pastList)}
            </>
          )}
        </div>

        {/* ── Bottom Section ── */}
        <div className="p-3 border-t border-slate-800/80 space-y-1 text-xs">
          <Link
            href="/profile"
            onClick={onCloseMobile}
            className="w-full flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-slate-400 hover:text-slate-200 hover:bg-slate-800/50 transition-colors"
          >
            <Settings size={15} />
            <span>{t.settings}</span>
          </Link>

          <button
            type="button"
            onClick={() => setHelpOpen(true)}
            className="w-full flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-slate-400 hover:text-slate-200 hover:bg-slate-800/50 transition-colors"
          >
            <HelpCircle size={15} />
            <span>{t.help}</span>
          </button>

          <button
            type="button"
            onClick={handleLogout}
            className="w-full flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-slate-400 hover:text-red-400 hover:bg-slate-800/50 transition-colors"
          >
            <LogOut size={15} />
            <span>{t.logout}</span>
          </button>
        </div>
      </aside>

      {/* Clean Help Info Modal */}
      {helpOpen && (
        <div
          className="fixed inset-0 z-50 bg-black/50 backdrop-blur-xs flex items-center justify-center p-4"
          onClick={() => setHelpOpen(false)}
        >
          <div
            className="bg-white dark:bg-[#0f172a] border border-slate-200 dark:border-slate-800 rounded-2xl p-6 max-w-md w-full shadow-xl space-y-3 text-slate-800 dark:text-slate-200"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between">
              <h3 className="font-bold text-sm text-slate-900 dark:text-white flex items-center gap-2">
                <HelpCircle size={16} className="text-[#f97316]" />
                <span>GR Sarthi Help & Workflow</span>
              </h3>
              <button
                type="button"
                onClick={() => setHelpOpen(false)}
                className="p-1 rounded-md hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <X size={15} />
              </button>
            </div>
            <ul className="text-xs space-y-2 text-slate-600 dark:text-slate-300 list-disc pl-4 leading-relaxed">
              <li>
                <strong>Upload Once in Document Library:</strong> Every PDF receives a permanent ID (<code>DOC-10001</code>) and remains searchable across all chats.
              </li>
              <li>
                <strong>Global or Scoped Search:</strong> By default, the chatbot searches all indexed PDFs automatically. Use the folder selector in the chat bar to restrict to specific documents.
              </li>
              <li>
                <strong>Attach PDF in Composer:</strong> Attached PDFs wait in the input bar until you type your question and press Send.
              </li>
              <li>
                <strong>Strict Citations:</strong> All factual answers cite the exact PDF filename and page number.
              </li>
            </ul>
          </div>
        </div>
      )}
    </>
  );
}
