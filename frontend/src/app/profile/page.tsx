"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import {
  User,
  Mail,
  Phone,
  Shield,
  Languages,
  Sun,
  Moon,
  Volume2,
  Check,
  Save,
  LogOut,
  ArrowLeft,
  CheckCircle2,
  Loader2,
} from "lucide-react";
import { useLanguage } from "@/context/LanguageContext";
import { useTheme } from "@/context/ThemeContext";
import { useAuth } from "@/context/AuthContext";
import { SupportedLanguage } from "@/lib/constants";
import { updateCurrentUserProfile } from "@/lib/api";

export default function ProfilePage() {
  const { language, setLanguage } = useLanguage();
  const { theme, setTheme } = useTheme();
  const { user, stats, refreshUser, logout } = useAuth();

  const [name, setName] = useState("");
  const [district, setDistrict] = useState("Chhatrapati Sambhajinagar");
  const [voiceAutoplay, setVoiceAutoplay] = useState(false);
  const [saving, setSaving] = useState(false);
  const [savedSuccess, setSavedSuccess] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    setName(user.full_name || user.username || "");
    const prefs = (user.preferences || {}) as Record<string, unknown>;
    if (typeof prefs.district === "string" && prefs.district) {
      setDistrict(prefs.district);
    }
    if (typeof prefs.voice_autoplay === "boolean") {
      setVoiceAutoplay(prefs.voice_autoplay);
    }
    if (typeof prefs.preferred_language === "string" && ["mr", "hi", "en"].includes(prefs.preferred_language)) {
      setLanguage(prefs.preferred_language as SupportedLanguage);
    }
  }, [user, setLanguage]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaveError(null);
    setSaving(true);
    try {
      await updateCurrentUserProfile({
        full_name: name.trim(),
        preferences: {
          district: district.trim(),
          preferred_language: language,
          dark_mode: theme === "dark",
          voice_autoplay: voiceAutoplay,
        },
      });
      if (typeof window !== "undefined") {
        localStorage.setItem("gr_voice_autoplay", String(voiceAutoplay));
      }
      await refreshUser();
      setSavedSuccess(true);
      setTimeout(() => setSavedSuccess(false), 3000);
    } catch (err: unknown) {
      setSaveError(err instanceof Error ? err.message : "Failed to save profile");
    } finally {
      setSaving(false);
    }
  };

  const displayName = name || user?.full_name || user?.username || "Citizen";
  const initials = (() => {
    const parts = displayName.trim().split(/\s+/).filter(Boolean);
    if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase();
    if (parts.length === 1 && parts[0].length >= 2) return parts[0].slice(0, 2).toUpperCase();
    return "GR";
  })();

  return (
    <div className="max-w-4xl mx-auto px-6 py-8 space-y-8">
      <div className="flex items-center justify-between">
        <Link
          href="/chat"
          className="inline-flex items-center gap-2 text-xs font-semibold text-muted-foreground hover:text-foreground transition-colors"
        >
          <ArrowLeft size={16} />
          <span>Back to Chat (मागे जा)</span>
        </Link>

        <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-primary/10 text-primary text-xs font-semibold">
          <Shield size={13} />
          <span>Isolated Citizen Account</span>
        </span>
      </div>

      <div className="space-y-1">
        <h1 className="text-2xl sm:text-3xl font-extrabold text-foreground tracking-tight">
          User Profile & Preferences (वापरकर्ता प्रोफाइल)
        </h1>
        <p className="text-sm text-muted-foreground">
          Manage your verified identity, theme, language, and per-user document & conversation workspace.
        </p>
      </div>

      {/* Profile Header Card */}
      <div className="p-6 rounded-2xl bg-card border border-border shadow-xs flex flex-col sm:flex-row items-center sm:items-start gap-5">
        <div className="w-20 h-20 rounded-2xl bg-[#1e293b] text-white flex items-center justify-center font-extrabold text-2xl border-2 border-slate-700 shadow-sm shrink-0">
          {initials}
        </div>

        <div className="space-y-1.5 text-center sm:text-left flex-1 min-w-0">
          <div className="flex flex-wrap justify-center sm:justify-start items-center gap-2">
            <h2 className="text-xl font-bold text-foreground">{displayName}</h2>
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 font-semibold text-[11px]">
              <Shield size={11} />
              <span>{user?.auth_provider === "google" ? "Google Verified" : "Registered Citizen"}</span>
            </span>
          </div>

          <div className="flex flex-wrap justify-center sm:justify-start gap-x-4 gap-y-1 text-xs text-muted-foreground">
            {user?.email && (
              <span className="inline-flex items-center gap-1">
                <Mail size={12} />
                {user.email}
                {user.is_email_verified && <CheckCircle2 size={12} className="text-emerald-500" />}
              </span>
            )}
            {user?.phone_number && (
              <span className="inline-flex items-center gap-1">
                <Phone size={12} />
                {user.phone_number}
                {user.is_phone_verified && <CheckCircle2 size={12} className="text-emerald-500" />}
              </span>
            )}
          </div>

          <p className="text-xs text-muted-foreground pt-0.5">
            District: <strong className="text-foreground">{district || "Maharashtra"}</strong>
          </p>
        </div>

        <div className="flex items-center gap-4 bg-muted/50 px-4 py-2.5 rounded-xl border border-border shrink-0 text-center">
          <div>
            <div className="text-lg font-extrabold text-foreground">{stats?.total_documents ?? 0}</div>
            <div className="text-[10px] text-muted-foreground uppercase font-semibold">My Docs</div>
          </div>
          <div className="w-px h-8 bg-border" />
          <div>
            <div className="text-lg font-extrabold text-foreground">{stats?.total_conversations ?? 0}</div>
            <div className="text-[10px] text-muted-foreground uppercase font-semibold">My Chats</div>
          </div>
        </div>
      </div>

      {/* Form Settings */}
      <form onSubmit={handleSave} className="space-y-6">
        {saveError && (
          <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-600 dark:text-rose-400 text-xs font-medium">
            {saveError}
          </div>
        )}

        <div className="p-6 rounded-2xl bg-card border border-border shadow-xs space-y-5">
          <h3 className="text-sm font-bold uppercase tracking-wider text-primary flex items-center gap-2">
            <User size={15} />
            <span>Personal Information</span>
          </h3>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-1.5">
              <label className="text-xs font-bold text-foreground uppercase tracking-wider">Full Name</label>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="w-full bg-muted/60 border border-border rounded-xl py-2 px-3 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/20"
                required
              />
            </div>

            <div className="space-y-1.5">
              <label className="text-xs font-bold text-foreground uppercase tracking-wider">
                Account Email (Verified Identifier)
              </label>
              <input
                type="email"
                value={user?.email || ""}
                readOnly
                className="w-full bg-muted/30 border border-border rounded-xl py-2 px-3 text-sm text-muted-foreground cursor-not-allowed"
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
                className="w-full bg-muted/60 border border-border rounded-xl py-2 px-3 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/20"
              />
            </div>
          </div>
        </div>

        {/* Language & Audio & Theme */}
        <div className="p-6 rounded-2xl bg-card border border-border shadow-xs space-y-5">
          <h3 className="text-sm font-bold uppercase tracking-wider text-primary flex items-center gap-2">
            <Languages size={15} />
            <span>Language, Theme & Audio Settings</span>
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
                        : "border-border hover:bg-muted/50"
                    }`}
                  >
                    <div className="text-xs font-bold text-foreground">{item.label}</div>
                    <div className="text-[10px] text-muted-foreground">{item.sub}</div>
                  </button>
                ))}
              </div>
            </div>

            <div className="pt-2 border-t border-border flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <div className="text-xs font-bold text-foreground flex items-center gap-1.5">
                  {theme === "dark" ? (
                    <Moon size={14} className="text-primary" />
                  ) : (
                    <Sun size={14} className="text-primary" />
                  )}
                  <span>Application Theme (थीम / स्वरूप)</span>
                </div>
                <div className="text-[11px] text-muted-foreground">
                  Switch between Light and Dark mode across the entire application and sidebar.
                </div>
              </div>
              <div className="inline-flex items-center p-1 rounded-xl bg-muted border border-border text-xs font-semibold shrink-0">
                <button
                  type="button"
                  onClick={() => setTheme("light")}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg transition-all ${
                    theme === "light"
                      ? "bg-card text-foreground shadow-xs border border-border"
                      : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  <Sun size={13} className="text-amber-500" />
                  <span>Light</span>
                </button>
                <button
                  type="button"
                  onClick={() => setTheme("dark")}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg transition-all ${
                    theme === "dark"
                      ? "bg-card text-foreground shadow-xs border border-border"
                      : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  <Moon size={13} className="text-indigo-400" />
                  <span>Dark</span>
                </button>
              </div>
            </div>

            <div className="pt-2 border-t border-border flex items-center justify-between">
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

        {/* Actions */}
        <div className="flex flex-col sm:flex-row items-center justify-between gap-3 pt-2">
          <button
            type="button"
            onClick={logout}
            className="w-full sm:w-auto px-5 py-2.5 rounded-xl border border-rose-200 dark:border-rose-900/40 text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-950/20 text-xs font-bold transition-colors flex items-center justify-center gap-2"
          >
            <LogOut size={14} />
            <span>Sign Out (लॉगआउट)</span>
          </button>

          <button
            type="submit"
            disabled={saving}
            className="w-full sm:w-auto px-6 py-2.5 rounded-xl bg-primary text-primary-foreground font-bold text-xs hover:opacity-90 disabled:opacity-60 shadow-sm transition-all flex items-center justify-center gap-2"
          >
            {saving ? (
              <Loader2 size={14} className="animate-spin" />
            ) : savedSuccess ? (
              <>
                <Check size={14} className="text-emerald-300" />
                <span>Preferences Saved to Account!</span>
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
