"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Mail, Lock, Eye, EyeOff, Sun, Moon } from "lucide-react";
import { MaharashtraEmblem } from "@/components/ui/MaharashtraEmblem";
import { useLanguage } from "@/context/LanguageContext";
import { SupportedLanguage } from "@/lib/constants";

export default function LoginPage() {
  const router = useRouter();
  const { language, setLanguage, t } = useLanguage();

  const [emailOrUser, setEmailOrUser] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(true);
  const [isDark, setIsDark] = useState(false);
  const [resetMessage, setResetMessage] = useState(false);

  useEffect(() => {
    if (typeof window !== "undefined") {
      const saved = localStorage.getItem("gr_sarthi_theme");
      const dark = saved === "dark" || document.documentElement.classList.contains("dark");
      setIsDark(dark);
    }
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

  const handleLogin = (e: React.FormEvent) => {
    e.preventDefault();
    if (typeof window !== "undefined") {
      const displayUser = emailOrUser.trim() || "Citizen User";
      localStorage.setItem("gr_sarthi_auth", JSON.stringify({ user: displayUser, isDemo: false }));
      localStorage.setItem("gr_user_name", displayUser.includes("@") ? displayUser.split("@")[0] : displayUser);
      if (displayUser.includes("@")) {
        localStorage.setItem("gr_user_email", displayUser);
      }
      window.dispatchEvent(new Event("gr-profile-updated"));
    }
    router.push("/chat");
  };

  const handleDemoLogin = () => {
    if (typeof window !== "undefined") {
      localStorage.setItem("gr_sarthi_auth", JSON.stringify({ user: "Demo User", isDemo: true }));
      localStorage.setItem("gr_user_name", "Demo User");
      localStorage.setItem("gr_user_email", "citizen@grsarthi.gov.in");
      window.dispatchEvent(new Event("gr-profile-updated"));
    }
    router.push("/chat");
  };

  return (
    <div className="min-h-screen w-full bg-[#f8fafc] dark:bg-[#090d16] text-slate-900 dark:text-slate-100 flex flex-col justify-between items-center p-4 sm:p-6 transition-colors">
      {/* ── Top Header Bar (Language Selector & Theme Toggle) ── */}
      <div className="w-full max-w-7xl flex justify-end items-center gap-3">
        {/* Centralized Language Selector Pill */}
        <div className="inline-flex items-center p-0.5 rounded-lg bg-slate-200/80 dark:bg-slate-800 border border-slate-300/70 dark:border-slate-700 text-xs font-semibold">
          <button
            type="button"
            onClick={() => setLanguage("en")}
            className={`px-3 py-1 rounded-md transition-all ${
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
            className={`px-3 py-1 rounded-md transition-all ${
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
            className={`px-3 py-1 rounded-md transition-all ${
              language === "hi"
                ? "bg-[#f97316] text-white shadow-xs"
                : "text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white"
            }`}
          >
            हिन्दी
          </button>
        </div>

        {/* Theme Toggle Button */}
        <button
          type="button"
          onClick={toggleTheme}
          className="p-2 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white hover:bg-slate-50 transition-colors shadow-2xs"
          title="Toggle Light/Dark Theme"
        >
          {isDark ? <Sun size={17} /> : <Moon size={17} />}
        </button>
      </div>

      {/* ── Center Login Card ── */}
      <div className="w-full max-w-md my-auto space-y-6">
        {/* Branding */}
        <div className="flex flex-col items-center text-center space-y-2">
          <MaharashtraEmblem size={64} className="mb-1" />
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
            {t.app_title}
          </h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            {t.app_subtitle}
          </p>
        </div>

        {/* Card */}
        <div className="bg-white dark:bg-[#0f172a] border border-slate-200/90 dark:border-slate-800 rounded-2xl shadow-md p-6 sm:p-8 space-y-5">
          <form onSubmit={handleLogin} className="space-y-4">
            {/* Email / Username */}
            <div className="space-y-1.5">
              <label className="text-xs font-semibold text-slate-700 dark:text-slate-300 block">
                {t.email_username}
              </label>
              <div className="relative flex items-center">
                <Mail size={16} className="absolute left-3 text-slate-400 dark:text-slate-500" />
                <input
                  type="text"
                  value={emailOrUser}
                  onChange={(e) => setEmailOrUser(e.target.value)}
                  placeholder={t.email_username_placeholder}
                  className="w-full pl-9 pr-3 py-2.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50/50 dark:bg-slate-800/40 text-xs sm:text-sm text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:border-[#f97316] focus:ring-1 focus:ring-[#f97316] transition-all"
                />
              </div>
            </div>

            {/* Password */}
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <label className="text-xs font-semibold text-slate-700 dark:text-slate-300">
                  {t.password}
                </label>
                <button
                  type="button"
                  onClick={() => setResetMessage(true)}
                  className="text-xs font-medium text-[#f97316] hover:text-[#ea580c] transition-colors"
                >
                  {t.forgot_password}
                </button>
              </div>
              <div className="relative flex items-center">
                <Lock size={16} className="absolute left-3 text-slate-400 dark:text-slate-500" />
                <input
                  type={showPassword ? "text" : "password"}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={t.password_placeholder}
                  className="w-full pl-9 pr-9 py-2.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50/50 dark:bg-slate-800/40 text-xs sm:text-sm text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:border-[#f97316] focus:ring-1 focus:ring-[#f97316] transition-all"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  className="absolute right-3 text-slate-400 hover:text-slate-600 dark:hover:text-slate-300 transition-colors"
                >
                  {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </div>

            {/* Remember Me */}
            <div className="flex items-center gap-2 pt-0.5">
              <input
                id="remember"
                type="checkbox"
                checked={rememberMe}
                onChange={(e) => setRememberMe(e.target.checked)}
                className="w-4 h-4 rounded border-slate-300 accent-[#f97316] cursor-pointer"
              />
              <label htmlFor="remember" className="text-xs font-medium text-slate-700 dark:text-slate-300 cursor-pointer">
                {t.remember_me}
              </label>
            </div>

            {/* Login Button */}
            {resetMessage && (
              <p className="text-xs text-emerald-600 dark:text-emerald-400 bg-emerald-50 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-800 rounded-lg px-3 py-2">
                Password reset instructions will be sent if an account matches your email/username.
              </p>
            )}
            <button
              type="submit"
              className="w-full py-2.5 rounded-lg bg-[#f97316] hover:bg-[#ea580c] text-white font-semibold text-xs sm:text-sm tracking-wide shadow-xs hover:shadow-sm transition-all active:scale-[0.99]"
            >
              {t.login}
            </button>
          </form>

          {/* Divider */}
          <div className="relative flex items-center justify-center">
            <div className="border-t border-slate-200 dark:border-slate-800 w-full" />
            <span className="bg-white dark:bg-[#0f172a] px-3 text-[11px] font-semibold text-slate-400 uppercase tracking-widest absolute">
              {t.or}
            </span>
          </div>

          {/* Continue as Demo User Button */}
          <button
            type="button"
            onClick={handleDemoLogin}
            className="w-full py-2.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800/80 hover:bg-slate-50 dark:hover:bg-slate-700/50 text-slate-700 dark:text-slate-200 font-semibold text-xs sm:text-sm transition-all shadow-2xs active:scale-[0.99]"
          >
            {t.continue_demo_user}
          </button>
        </div>
      </div>

      {/* ── Footer ── */}
      <footer className="text-[11px] text-slate-400 dark:text-slate-500 text-center py-2">
        {t.govt_footer}
      </footer>
    </div>
  );
}
