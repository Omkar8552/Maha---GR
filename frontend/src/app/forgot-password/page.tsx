"use client";

import React, { useState } from "react";
import Link from "next/link";
import { Mail, ArrowLeft, Sun, Moon, Loader2, CheckCircle2, AlertCircle } from "lucide-react";
import { MaharashtraEmblem } from "@/components/ui/MaharashtraEmblem";
import { useLanguage } from "@/context/LanguageContext";
import { useTheme } from "@/context/ThemeContext";
import { forgotPassword } from "@/lib/api";

export default function ForgotPasswordPage() {
  const { language, setLanguage, t } = useLanguage();
  const { isDark, toggleTheme } = useTheme();

  const [email, setEmail] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccessMsg(null);
    const emailPattern = /^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$/;
    if (!emailPattern.test(email.trim())) {
      setError("Please enter a valid registered email address.");
      return;
    }

    setSubmitting(true);
    try {
      const res = await forgotPassword(email.trim());
      setSuccessMsg(res.message);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not process password reset request.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen w-full bg-background text-foreground flex flex-col justify-between items-center p-4 sm:p-6 transition-colors">
      <div className="w-full max-w-7xl flex justify-between items-center gap-3">
        <Link
          href="/login"
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft size={15} />
          <span>Back to Login</span>
        </Link>
        <div className="flex items-center gap-2">
          <div className="inline-flex items-center p-0.5 rounded-lg bg-muted border border-border text-xs font-semibold">
            {(["en", "mr", "hi"] as const).map((code) => (
              <button
                key={code}
                type="button"
                onClick={() => setLanguage(code)}
                className={`px-3 py-1 rounded-md transition-all ${
                  language === code
                    ? "bg-[#f97316] text-white shadow-xs"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                {code === "en" ? "EN" : code === "mr" ? "मराठी" : "हिन्दी"}
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={toggleTheme}
            className="p-2 rounded-lg border border-border bg-card text-muted-foreground hover:text-foreground"
            title="Toggle Theme"
          >
            {isDark ? <Sun size={17} /> : <Moon size={17} />}
          </button>
        </div>
      </div>

      <div className="w-full max-w-md my-auto space-y-5">
        <div className="flex flex-col items-center text-center space-y-1.5">
          <MaharashtraEmblem size={56} className="mb-1" />
          <h1 className="text-2xl font-bold tracking-tight text-foreground">Reset Password</h1>
          <p className="text-xs text-muted-foreground">
            Enter your registered email address and we&apos;ll send a secure, expiring reset link.
          </p>
        </div>

        <div className="bg-card border border-border rounded-2xl shadow-md p-6 sm:p-8 space-y-4">
          {error && (
            <div className="flex items-start gap-2 p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-600 dark:text-rose-400 text-xs font-medium">
              <AlertCircle size={15} className="shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          {successMsg && (
            <div className="flex items-start gap-2 p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-700 dark:text-emerald-400 text-xs font-medium">
              <CheckCircle2 size={16} className="shrink-0 mt-0.5" />
              <span>{successMsg}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <label htmlFor="forgot-email" className="text-xs font-semibold text-foreground block">
                Registered Email Address
              </label>
              <div className="relative flex items-center">
                <Mail size={15} className="absolute left-3 text-muted-foreground" />
                <input
                  id="forgot-email"
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@example.com"
                  className="w-full pl-9 pr-3 py-2.5 rounded-xl border border-border bg-muted/40 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:border-[#f97316] focus:ring-1 focus:ring-[#f97316]"
                  required
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full py-2.5 rounded-xl bg-[#f97316] hover:bg-[#ea580c] disabled:opacity-60 text-white font-semibold text-sm flex items-center justify-center gap-2 transition-all"
            >
              {submitting && <Loader2 size={16} className="animate-spin" />}
              <span>{submitting ? "Sending Reset Link..." : "Send Password Reset Link"}</span>
            </button>
          </form>

          <div className="pt-2 border-t border-border flex items-center justify-between text-xs text-muted-foreground">
            <Link href="/login" className="font-semibold text-[#f97316] hover:underline">
              Return to Sign In
            </Link>
            <Link href="/signup" className="font-semibold text-[#f97316] hover:underline">
              Create New Account
            </Link>
          </div>
        </div>
      </div>

      <footer className="text-[11px] text-muted-foreground text-center py-2">
        {t.govt_footer}
      </footer>
    </div>
  );
}
