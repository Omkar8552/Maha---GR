"use client";

import React, { useState, useRef, useEffect } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ChevronLeft,
  ChevronRight,
  Menu,
  Sun,
  Moon,
  User,
  LogOut,
  FileText,
  Sparkles,
  Download,
  Shield,
} from "lucide-react";
import { MaharashtraEmblem } from "@/components/ui/MaharashtraEmblem";
import { useLanguage } from "@/context/LanguageContext";

interface HeaderProps {
  sidebarCollapsed?: boolean;
  onToggleSidebar?: () => void;
  onOpenMobileSidebar?: () => void;
}

function getInitials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase();
  if (parts.length === 1 && parts[0].length >= 2) return parts[0].slice(0, 2).toUpperCase();
  return "DU";
}

export function Header({
  sidebarCollapsed = false,
  onToggleSidebar,
  onOpenMobileSidebar,
}: HeaderProps) {
  const { language, setLanguage, t } = useLanguage();
  const [isDark, setIsDark] = useState(false);
  const [isProfileOpen, setIsProfileOpen] = useState(false);
  const [userName, setUserName] = useState("Demo User");
  const [userEmail, setUserEmail] = useState("citizen@grsarthi.gov.in");
  const profileMenuRef = useRef<HTMLDivElement>(null);
  const router = useRouter();

  const loadUserAndTheme = () => {
    if (typeof window === "undefined") return;
    const savedTheme = localStorage.getItem("gr_sarthi_theme");
    const darkActive = savedTheme === "dark" || document.documentElement.classList.contains("dark");
    setIsDark(darkActive);

    const savedName = localStorage.getItem("gr_user_name");
    const savedEmail = localStorage.getItem("gr_user_email");
    if (savedName) setUserName(savedName);
    if (savedEmail) setUserEmail(savedEmail);
  };

  useEffect(() => {
    loadUserAndTheme();
    window.addEventListener("gr-profile-updated", loadUserAndTheme);
    return () => window.removeEventListener("gr-profile-updated", loadUserAndTheme);
  }, []);

  const toggleTheme = () => {
    const nextDark = !isDark;
    setIsDark(nextDark);
    if (nextDark) {
      document.documentElement.classList.add("dark");
      localStorage.setItem("gr_sarthi_theme", "dark");
    } else {
      document.documentElement.classList.remove("dark");
      localStorage.setItem("gr_sarthi_theme", "light");
    }
  };

  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (profileMenuRef.current && !profileMenuRef.current.contains(event.target as Node)) {
        setIsProfileOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const handleLogout = () => {
    setIsProfileOpen(false);
    if (typeof window !== "undefined") {
      localStorage.removeItem("gr_sarthi_auth");
    }
    router.push("/login");
  };

  const initials = getInitials(userName);

  return (
    <header className="h-14 border-b border-slate-200/80 dark:border-slate-800 bg-white/95 dark:bg-[#0c1322]/95 backdrop-blur-md px-4 sm:px-6 flex items-center justify-between sticky top-0 z-30 transition-colors">
      {/* ── Left Branding & Sidebar Toggle Icons ── */}
      <div className="flex items-center gap-2 sm:gap-3">
        {/* Mobile Sidebar Drawer Button */}
        <button
          type="button"
          onClick={onOpenMobileSidebar}
          className="md:hidden p-1.5 rounded-md text-slate-500 hover:text-slate-800 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
          title="Open Navigation Menu"
        >
          <Menu size={18} />
        </button>

        {/* Desktop Sidebar Collapse Button */}
        <button
          type="button"
          onClick={onToggleSidebar}
          className="hidden md:inline-flex p-1.5 rounded-md text-slate-500 hover:text-slate-800 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
          title={sidebarCollapsed ? "Expand Sidebar" : "Collapse Sidebar"}
        >
          {sidebarCollapsed ? <ChevronRight size={18} /> : <ChevronLeft size={18} />}
        </button>

        <Link href="/chat" className="flex items-center gap-2.5">
          <MaharashtraEmblem size={28} />
          <span className="font-bold text-sm sm:text-base tracking-tight text-slate-900 dark:text-white">
            {t.app_title}
          </span>
        </Link>
      </div>

      {/* ── Right Controls (Language Selector, Theme, User Avatar Dropdown) ── */}
      <div className="flex items-center gap-2 sm:gap-3">
        <div className="inline-flex items-center p-0.5 rounded-lg bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-xs font-semibold">
          <button
            type="button"
            onClick={() => setLanguage("en")}
            className={`px-2.5 sm:px-3 py-1 rounded-md transition-all ${
              language === "en"
                ? "bg-[#f97316] text-white shadow-xs"
                : "text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white"
            }`}
          >
            EN
          </button>
          <button
            type="button"
            onClick={() => setLanguage("mr")}
            className={`px-2.5 sm:px-3 py-1 rounded-md transition-all ${
              language === "mr"
                ? "bg-[#f97316] text-white shadow-xs"
                : "text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white"
            }`}
          >
            मराठी
          </button>
          <button
            type="button"
            onClick={() => setLanguage("hi")}
            className={`px-2.5 sm:px-3 py-1 rounded-md transition-all ${
              language === "hi"
                ? "bg-[#f97316] text-white shadow-xs"
                : "text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white"
            }`}
          >
            हिन्दी
          </button>
        </div>

        <button
          type="button"
          onClick={toggleTheme}
          className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white transition-colors"
          title="Toggle Theme"
        >
          {isDark ? <Sun size={16} /> : <Moon size={16} />}
        </button>

        {/* Interactive User Profile Avatar & Dropdown */}
        <div className="relative" ref={profileMenuRef}>
          <button
            type="button"
            onClick={() => setIsProfileOpen(!isProfileOpen)}
            className="w-8 h-8 rounded-full bg-[#1e293b] text-white flex items-center justify-center font-bold text-xs shadow-xs border border-slate-700 hover:ring-2 hover:ring-[#f97316]/50 transition-all cursor-pointer select-none"
            title={`${userName} (Profile Menu)`}
            aria-expanded={isProfileOpen}
          >
            {initials}
          </button>

          {isProfileOpen && (
            <div className="absolute right-0 mt-2 w-72 rounded-2xl bg-white dark:bg-[#0c1322] border border-slate-200 dark:border-slate-800 shadow-xl py-2 z-50 text-xs animate-in fade-in slide-in-from-top-2 duration-150">
              <div className="px-4 py-3 border-b border-slate-100 dark:border-slate-800/80">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded-full bg-[#1e293b] text-white flex items-center justify-center font-bold text-sm border border-slate-700">
                    {initials}
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="font-bold text-slate-900 dark:text-white truncate">
                      {userName}
                    </div>
                    <div className="text-[11px] text-slate-500 dark:text-slate-400 truncate">
                      {userEmail}
                    </div>
                    <div className="mt-1 inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 font-semibold text-[10px]">
                      <Shield size={10} />
                      <span>Citizen (नागरिक)</span>
                    </div>
                  </div>
                </div>
              </div>

              <div className="py-1">
                <Link
                  href="/profile"
                  onClick={() => setIsProfileOpen(false)}
                  className="flex items-center justify-between px-4 py-2.5 text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800/60 transition-colors"
                >
                  <div className="flex items-center gap-2.5">
                    <User size={15} className="text-[#f97316]" />
                    <span>My Profile & Preferences</span>
                  </div>
                  <ChevronRight size={13} className="text-slate-400" />
                </Link>

                <Link
                  href="/documents"
                  onClick={() => setIsProfileOpen(false)}
                  className="flex items-center justify-between px-4 py-2.5 text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800/60 transition-colors"
                >
                  <div className="flex items-center gap-2.5">
                    <FileText size={15} className="text-slate-400" />
                    <span>Document Library</span>
                  </div>
                  <ChevronRight size={13} className="text-slate-400" />
                </Link>

                <Link
                  href="/summarize"
                  onClick={() => setIsProfileOpen(false)}
                  className="flex items-center justify-between px-4 py-2.5 text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800/60 transition-colors"
                >
                  <div className="flex items-center gap-2.5">
                    <Sparkles size={15} className="text-amber-500" />
                    <span>GR Summarizer</span>
                  </div>
                  <ChevronRight size={13} className="text-slate-400" />
                </Link>

                <Link
                  href="/admin/gr-import"
                  onClick={() => setIsProfileOpen(false)}
                  className="flex items-center justify-between px-4 py-2.5 text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800/60 transition-colors"
                >
                  <div className="flex items-center gap-2.5">
                    <Download size={15} className="text-blue-500" />
                    <span>Live GR Portal Sync</span>
                  </div>
                  <ChevronRight size={13} className="text-slate-400" />
                </Link>
              </div>

              <div className="pt-1 mt-1 border-t border-slate-100 dark:border-slate-800/80">
                <button
                  type="button"
                  onClick={handleLogout}
                  className="w-full flex items-center gap-2.5 px-4 py-2.5 text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-950/20 transition-colors text-left font-semibold"
                >
                  <LogOut size={15} />
                  <span>Logout (लॉगआउट)</span>
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
