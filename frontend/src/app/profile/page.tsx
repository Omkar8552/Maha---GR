"use client";

import React, { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import {
  User,
  Mail,
  Shield,
  Languages,
  Sun,
  Moon,
  Volume2,
  Check,
  Save,
  LogOut,
  ArrowLeft,
  FileText,
  MessageSquare,
  Sparkles,
} from "lucide-react";
import { useLanguage } from "@/context/LanguageContext";
import { SupportedLanguage } from "@/lib/constants";
import { fetchDashboardStats } from "@/lib/api";

export default function ProfilePage() {
  const router = useRouter();
  const { language, setLanguage } = useLanguage();

  const [name, setName] = useState("Demo User");
  const [email, setEmail] = useState("citizen@grsarthi.gov.in");
  const [district, setDistrict] = useState("Chhatrapati Sambhajinagar");
  const [voiceAutoplay, setVoiceAutoplay] = useState(false);
  const [savedSuccess, setSavedSuccess] = useState(false);
  const [stats, setStats] = useState({ total_documents: 0, total_conversations: 0 });

  useEffect(() => {
    if (typeof window !== "undefined") {
      const savedName = localStorage.getItem("gr_user_name");
      const savedEmail = localStorage.getItem("gr_user_email");
      const savedDistrict = localStorage.getItem("gr_user_district");
      const savedAutoplay = localStorage.getItem("gr_voice_autoplay");

      if (savedName) setName(savedName);
      if (savedEmail) setEmail(savedEmail);
      if (savedDistrict) setDistrict(savedDistrict);
      if (savedAutoplay) setVoiceAutoplay(savedAutoplay === "true");
    }

    fetchDashboardStats()
      .then((data) => {
        setStats({
          total_documents: data.total_documents || 0,
          total_conversations: data.total_conversations || 0,
        });
      })
      .catch(() => {});
  }, []);

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    if (typeof window !== "undefined") {
      localStorage.setItem("gr_user_name", name);
      localStorage.setItem("gr_user_email", email);
      localStorage.setItem("gr_user_district", district);
      localStorage.setItem("gr_voice_autoplay", String(voiceAutoplay));
      window.dispatchEvent(new Event("gr-profile-updated"));
    }
    setSavedSuccess(true);
    setTimeout(() => setSavedSuccess(false), 3000);
  };

  const initials = (() => {
    const parts = name.trim().split(/\s+/).filter(Boolean);
    if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase();
    if (parts.length === 1 && parts[0].length >= 2) return parts[0].slice(0, 2).toUpperCase();
    return "DU";
  })();

  const handleLogout = () => {
    if (typeof window !== "undefined") {
      localStorage.removeItem("gr_sarthi_auth");
    }
    router.push("/login");
  };

  return (
    <div className="max-w-4xl mx-auto px-6 py-8 space-y-8">
      {/* ── Top Bar ────────────────────────────────────────────────── */}
      <div className="flex items-center justify-between">
        <Link
          href="/chat"
          className="inline-flex items-center gap-2 text-xs font-semibold text-slate-500 hover:text-slate-900 dark:hover:text-white transition-colors"
        >
          <ArrowLeft size={16} />
          <span>Back to Chat (मागे जा)</span>
        </Link>

        <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-primary/10 text-primary text-xs font-semibold">
          <Shield size={13} />
          <span>Verified Citizen Profile</span>
        </span>
      </div>

      <div className="space-y-1">
        <h1 className="text-2xl sm:text-3xl font-extrabold text-foreground tracking-tight">
          User Profile & Preferences (वापरकर्ता प्रोफाइल)
        </h1>
        <p className="text-sm text-muted-foreground">
          Manage your account details, default intelligence language, and administrative preferences.
        </p>
      </div>

      {/* ── Profile Header Card ─────────────────────────────────────── */}
      <div className="p-6 rounded-2xl bg-card border shadow-xs flex flex-col sm:flex-row items-center sm:items-start gap-5">
        <div className="w-20 h-20 rounded-2xl bg-[#1e293b] text-white flex items-center justify-center font-extrabold text-2xl border-2 border-slate-700 shadow-sm shrink-0">
          {initials}
        </div>
        <div className="space-y-1 text-center sm:text-left flex-1 min-w-0">
          <div className="flex flex-col sm:flex-row sm:items-center gap-2">
            <h2 className="text-xl font-bold text-foreground">{name}</h2>
            <span className="inline-flex items-center self-center sm:self-auto gap-1 px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 font-semibold text-[11px]">
              <Shield size={11} />
              <span>Active Citizen (नागरिक)</span>
            </span>
          </div>
          <p className="text-xs text-muted-foreground">{email}</p>
          <p className="text-xs text-muted-foreground pt-1">
            District: <strong className="text-foreground">{district}</strong>, Maharashtra
          </p>
        </div>

        {/* Stats Pill */}
        <div className="flex items-center gap-4 bg-muted/50 px-4 py-2.5 rounded-xl border shrink-0 text-center">
          <div>
            <div className="text-lg font-extrabold text-foreground">{stats.total_documents}</div>
            <div className="text-[10px] text-muted-foreground uppercase font-semibold">Docs</div>
          </div>
          <div className="w-px h-8 bg-border" />
          <div>
            <div className="text-lg font-extrabold text-foreground">{stats.total_conversations}</div>
            <div className="text-[10px] text-muted-foreground uppercase font-semibold">Chats</div>
          </div>
        </div>
      </div>

      {/* ── Form Settings ───────────────────────────────────────────── */}
      <form onSubmit={handleSave} className="space-y-6">
        <div className="p-6 rounded-2xl bg-card border shadow-xs space-y-5">
          <h3 className="text-sm font-bold uppercase tracking-wider text-primary flex items-center gap-2">
            <User size={15} />
            <span>Personal Information</span>
          </h3>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-1.5">
              <label className="text-xs font-bold text-foreground uppercase tracking-wider">
                Full Name
              </label>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="w-full bg-muted/60 border rounded-xl py-2 px-3 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/20"
                required
              />
            </div>

            <div className="space-y-1.5">
              <label className="text-xs font-bold text-foreground uppercase tracking-wider">
                Email Address
              </label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full bg-muted/60 border rounded-xl py-2 px-3 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/20"
                required
              />
            </div>

            <div className="sm:col-span-2 space-y-1.5">
              <label className="text-xs font-bold text-foreground uppercase tracking-wider">
                District / Region (जिल्हा)
              </label>
              <input
                type="text"
                value={district}
                onChange={(e) => setDistrict(e.target.value)}
                className="w-full bg-muted/60 border rounded-xl py-2 px-3 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/20"
              />
            </div>
          </div>
        </div>

        {/* ── Language & Accessibility ──────────────────────────────── */}
        <div className="p-6 rounded-2xl bg-card border shadow-xs space-y-5">
          <h3 className="text-sm font-bold uppercase tracking-wider text-primary flex items-center gap-2">
            <Languages size={15} />
            <span>Language & Audio Settings</span>
          </h3>

          <div className="space-y-4">
            <div className="space-y-2">
              <label className="text-xs font-bold text-foreground uppercase tracking-wider">
                Preferred Interface & Response Language
              </label>
              <div className="grid grid-cols-3 gap-2">
                {[
                  { code: "mr", label: "मराठी (Marathi)", sub: "राजभाषा" },
                  { code: "en", label: "English", sub: "Official" },
                  { code: "hi", label: "हिन्दी (Hindi)", sub: "मानक" },
                ].map((item) => (
                  <button
                    key={item.code}
                    type="button"
                    onClick={() => setLanguage(item.code as SupportedLanguage)}
                    className={`py-3 px-4 rounded-xl border text-left transition-all ${
                      language === item.code
                        ? "border-[#f97316] bg-[#f97316]/5 ring-1 ring-[#f97316]"
                        : "hover:bg-muted/50"
                    }`}
                  >
                    <div className="text-xs font-bold text-foreground">{item.label}</div>
                    <div className="text-[10px] text-muted-foreground">{item.sub}</div>
                  </button>
                ))}
              </div>
            </div>

            <div className="pt-2 border-t flex items-center justify-between">
              <div>
                <div className="text-xs font-bold text-foreground flex items-center gap-1.5">
                  <Volume2 size={14} className="text-primary" />
                  <span>Voice Text-to-Speech Autoplay</span>
                </div>
                <div className="text-[11px] text-muted-foreground">
                  Automatically read aloud AI responses in Marathi, Hindi, or English.
                </div>
              </div>
              <input
                type="checkbox"
                checked={voiceAutoplay}
                onChange={(e) => setVoiceAutoplay(e.target.checked)}
                className="w-4 h-4 rounded text-primary focus:ring-primary cursor-pointer"
              />
            </div>
          </div>
        </div>

        {/* ── Save and Logout Actions ───────────────────────────────── */}
        <div className="flex flex-col sm:flex-row items-center justify-between gap-3 pt-2">
          <button
            type="button"
            onClick={handleLogout}
            className="w-full sm:w-auto px-5 py-2.5 rounded-xl border border-rose-200 dark:border-rose-900/40 text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-950/20 text-xs font-bold transition-colors flex items-center justify-center gap-2"
          >
            <LogOut size={14} />
            <span>Sign Out (लॉगआउट)</span>
          </button>

          <button
            type="submit"
            className="w-full sm:w-auto px-6 py-2.5 rounded-xl bg-primary text-primary-foreground font-bold text-xs hover:opacity-90 shadow-sm transition-all flex items-center justify-center gap-2"
          >
            {savedSuccess ? (
              <>
                <Check size={14} className="text-emerald-300" />
                <span>Changes Saved Successfully!</span>
              </>
            ) : (
              <>
                <Save size={14} />
                <span>Save Preferences</span>
              </>
            )}
          </button>
        </div>
      </form>
    </div>
  );
}
