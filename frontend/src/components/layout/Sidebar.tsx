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
  GitCompare,
  X,
} from "lucide-react";
import { MaharashtraEmblem } from "@/components/ui/MaharashtraEmblem";
import { useLanguage } from "@/context/LanguageContext";
import { useAuth } from "@/context/AuthContext";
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
  const { logout } = useAuth();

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

  const handleLogout = async () => {
    await logout();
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
        <span className="text-[11px] font-semibold text-sidebar-muted block px-2">
          {label}
        </span>
        {items.map((item) => {
          const isActive = pathname === `/chat/${item.conversation_id}`;
          return (
            <Link
              key={item.conversation_id}
              href={`/chat/${item.conversation_id}`}
              onClick={onCloseMobile}
              className={`group flex items-center justify-between px-2.5 py-2 rounded-lg transition-colors ${
                isActive
                  ? "bg-sidebar-active text-sidebar-active-foreground font-medium border border-orange-500/20"
                  : "text-sidebar-foreground hover:bg-sidebar-hover border border-transparent"
              }`}
            >
              <div className="flex items-center gap-2.5 min-w-0">
                <MessageSquare
                  size={14}
                  className={`shrink-0 ${
                    isActive
                      ? "text-[#f97316]"
                      : "text-sidebar-muted group-hover:text-sidebar-foreground"
                  }`}
                />
                <span className="truncate">{item.title || "New Consultation"}</span>
              </div>
              <div className="flex items-center gap-0.5 opacity-0 group-hover:opacity-100 transition-opacity shrink-0">
                <button
                  type="button"
                  onClick={(e) => handleRename(e, item)}
                  className="p-1 text-sidebar-muted hover:text-[#f97316] transition-colors"
                  title="Rename conversation"
                >
                  <Pencil size={11} />
                </button>
                <button
                  type="button"
                  onClick={(e) => handleDelete(e, item.conversation_id)}
                  className="p-1 text-sidebar-muted hover:text-rose-500 transition-colors"
                  title="Delete conversation"
                >
                  <Trash2 size={11} />
                </button>
              </div>
            </Link>
          );
        })}
      </div>
    );
  };

  if (collapsed && !mobileOpen) {
    return (
      <aside className="hidden md:flex w-16 bg-sidebar border-r border-sidebar-border flex-col justify-between items-center py-4 text-sidebar-foreground transition-colors select-none shrink-0">
        <div className="space-y-4 flex flex-col items-center">
          <MaharashtraEmblem size={32} />
          <button
            type="button"
            onClick={() => router.push("/chat")}
            className="w-10 h-10 rounded-xl bg-[#f97316] text-white flex items-center justify-center hover:bg-[#ea580c] transition-all shadow-xs"
            title={t.new_chat}
          >
            <Plus size={18} />
          </button>
          <Link
            href="/documents"
            className={`p-2.5 rounded-lg transition-colors ${
              pathname.startsWith("/documents")
                ? "bg-sidebar-active text-sidebar-active-foreground"
                : "text-sidebar-muted hover:text-sidebar-foreground hover:bg-sidebar-hover"
            }`}
            title="Document Library"
          >
            <FolderOpen size={18} />
          </Link>
          <Link
            href="/summarize"
            className={`p-2.5 rounded-lg transition-colors ${
              pathname === "/summarize"
                ? "bg-sidebar-active text-sidebar-active-foreground"
                : "text-sidebar-muted hover:text-sidebar-foreground hover:bg-sidebar-hover"
            }`}
            title="GR Summarizer"
          >
            <BookOpen size={18} />
          </Link>
          <Link
            href="/compare"
            className={`p-2.5 rounded-lg transition-colors ${
              pathname === "/compare"
                ? "bg-sidebar-active text-sidebar-active-foreground"
                : "text-sidebar-muted hover:text-sidebar-foreground hover:bg-sidebar-hover"
            }`}
            title="Compare GRs"
          >
            <GitCompare size={18} />
          </Link>
        </div>
        <div className="space-y-3">
          <Link
            href="/admin/gr-import"
            className={`p-2.5 rounded-lg block transition-colors ${
              pathname === "/admin/gr-import"
                ? "bg-sidebar-active text-sidebar-active-foreground"
                : "text-sidebar-muted hover:text-sidebar-foreground hover:bg-sidebar-hover"
            }`}
            title={t.gr_import_title}
          >
            <DownloadCloud size={18} />
          </Link>
          <Link
            href="/profile"
            className={`p-2.5 rounded-lg block transition-colors ${
              pathname === "/profile"
                ? "bg-sidebar-active text-sidebar-active-foreground"
                : "text-sidebar-muted hover:text-sidebar-foreground hover:bg-sidebar-hover"
            }`}
            title={t.settings}
          >
            <Settings size={18} />
          </Link>
          <button
            type="button"
            onClick={handleLogout}
            className="p-2.5 rounded-lg text-sidebar-muted hover:text-rose-500 hover:bg-sidebar-hover block transition-colors"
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
        } w-64 sm:w-72 bg-sidebar border-r border-sidebar-border flex-col justify-between h-screen text-sidebar-foreground shrink-0 transition-colors select-none`}
      >
        {/* ── Top Header & Primary Actions ── */}
        <div className="p-4 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-3 min-w-0">
              <MaharashtraEmblem size={36} />
              <div className="min-w-0">
                <h2 className="text-base font-bold text-foreground tracking-tight leading-tight truncate">
                  {t.app_title}
                </h2>
                <p className="text-[11px] text-sidebar-muted truncate">
                  {t.app_subtitle}
                </p>
              </div>
            </div>
            {mobileOpen && (
              <button
                type="button"
                onClick={onCloseMobile}
                className="md:hidden p-1.5 rounded-lg text-sidebar-muted hover:text-foreground hover:bg-sidebar-hover"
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
                  ? "bg-sidebar-active text-sidebar-active-foreground border border-orange-500/20"
                  : "text-sidebar-foreground hover:bg-sidebar-hover border border-transparent"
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
                  ? "bg-sidebar-active text-sidebar-active-foreground font-semibold"
                  : "text-sidebar-foreground hover:bg-sidebar-hover"
              }`}
            >
              <BookOpen size={14} className={pathname === "/summarize" ? "text-[#f97316] shrink-0" : "text-sidebar-muted shrink-0"} />
              <span className="truncate">GR Summarizer</span>
            </Link>

            <Link
              href="/compare"
              onClick={onCloseMobile}
              className={`flex items-center gap-2.5 px-3 py-1.5 rounded-xl text-xs font-medium transition-colors ${
                pathname === "/compare"
                  ? "bg-sidebar-active text-sidebar-active-foreground font-semibold"
                  : "text-sidebar-foreground hover:bg-sidebar-hover"
              }`}
            >
              <GitCompare size={14} className={pathname === "/compare" ? "text-[#f97316] shrink-0" : "text-sidebar-muted shrink-0"} />
              <span className="truncate">Compare GRs</span>
            </Link>

            <Link
              href="/admin/gr-import"
              onClick={onCloseMobile}
              className={`flex items-center gap-2.5 px-3 py-1.5 rounded-xl text-xs font-medium transition-colors ${
                pathname === "/admin/gr-import"
                  ? "bg-sidebar-active text-sidebar-active-foreground font-semibold"
                  : "text-sidebar-foreground hover:bg-sidebar-hover"
              }`}
            >
              <DownloadCloud size={14} className={pathname === "/admin/gr-import" ? "text-[#f97316] shrink-0" : "text-sidebar-muted shrink-0"} />
              <span className="truncate">{t.gr_import_title}</span>
            </Link>
          </div>

          <div className="relative flex items-center pt-1">
            <Search size={14} className="absolute left-3 text-sidebar-muted" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search conversations..."
              className="w-full pl-8 pr-3 py-1.5 rounded-lg bg-muted/70 border border-sidebar-border text-xs text-foreground placeholder:text-sidebar-muted focus:outline-none focus:border-[#f97316]"
            />
          </div>
        </div>

        {/* ── Chat History ── */}
        <div className="flex-1 overflow-y-auto px-3 space-y-4 text-xs">
          <span className="text-[11px] font-bold text-sidebar-muted tracking-wider uppercase block px-2">
            {t.chat_history}
          </span>

          {filtered.length === 0 ? (
            <p className="px-2 text-[11px] text-sidebar-muted">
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
        <div className="p-3 border-t border-sidebar-border space-y-1 text-xs">
          <Link
            href="/profile"
            onClick={onCloseMobile}
            className={`w-full flex items-center gap-2.5 px-2.5 py-2 rounded-lg transition-colors ${
              pathname === "/profile"
                ? "bg-sidebar-active text-sidebar-active-foreground font-semibold"
                : "text-sidebar-muted hover:text-sidebar-foreground hover:bg-sidebar-hover"
            }`}
          >
            <Settings size={15} />
            <span>{t.settings}</span>
          </Link>

          <button
            type="button"
            onClick={() => setHelpOpen(true)}
            className="w-full flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-sidebar-muted hover:text-sidebar-foreground hover:bg-sidebar-hover transition-colors"
          >
            <HelpCircle size={15} />
            <span>{t.help}</span>
          </button>

          <button
            type="button"
            onClick={handleLogout}
            className="w-full flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-sidebar-muted hover:text-rose-500 hover:bg-sidebar-hover transition-colors"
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
            className="bg-card border border-border rounded-2xl p-6 max-w-md w-full shadow-xl space-y-3 text-card-foreground"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between">
              <h3 className="font-bold text-sm text-foreground flex items-center gap-2">
                <HelpCircle size={16} className="text-[#f97316]" />
                <span>GR Sarthi Help & Workflow</span>
              </h3>
              <button
                type="button"
                onClick={() => setHelpOpen(false)}
                className="p-1 rounded-md text-muted-foreground hover:text-foreground hover:bg-muted"
              >
                <X size={15} />
              </button>
            </div>
            <ul className="text-xs space-y-2 text-muted-foreground list-disc pl-4 leading-relaxed">
              <li>
                <strong className="text-foreground">Upload Once in Document Library:</strong> Every PDF receives a permanent ID (<code>DOC-10001</code>) and remains searchable across all chats.
              </li>
              <li>
                <strong className="text-foreground">Global or Scoped Search:</strong> By default, the chatbot searches all indexed PDFs automatically. Use the folder selector in the chat bar to restrict to specific documents.
              </li>
              <li>
                <strong className="text-foreground">Attach PDF in Composer:</strong> Attached PDFs wait in the input bar until you type your question and press Send.
              </li>
              <li>
                <strong className="text-foreground">Strict Citations:</strong> All factual answers cite the exact PDF filename and page number.
              </li>
            </ul>
          </div>
        </div>
      )}
    </>
  );
}
