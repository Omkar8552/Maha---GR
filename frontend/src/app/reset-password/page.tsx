"use client";

import React, { Suspense, useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams, useRouter } from "next/navigation";
import { Lock, Eye, EyeOff, Sun, Moon, CheckCircle2, Circle, Loader2, AlertCircle, ArrowLeft } from "lucide-react";
import { MaharashtraEmblem } from "@/components/ui/MaharashtraEmblem";
import { useLanguage } from "@/context/LanguageContext";
import { useTheme } from "@/context/ThemeContext";
import { resetPassword } from "@/lib/api";

function ResetPasswordInner() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const { language, setLanguage, t } = useLanguage();
  const { isDark, toggleTheme } = useTheme();

  const token = searchParams?.get("token") || "";
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [showConfirmPw, setShowConfirmPw] = useState(false);

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [doneMessage, setDoneMessage] = useState<string | null>(null);

  const pwChecks = useMemo(() => {
    return {
      length: newPassword.length >= 8,
      upper: /[A-Z]/.test(newPassword),
      lower: /[a-z]/.test(newPassword),
      digit: /\d/.test(newPassword),
      special: /[!@#$%^&*()_+\-=\[\]{};':"\\|,.<>/?`~]/.test(newPassword),
    };
  }, [newPassword]);

  const strengthScore = Object.values(pwChecks).filter(Boolean).length;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!token || token.length < 10) {
      setError("Invalid or missing password reset token. Please request a new reset link.");
      return;
    }
    if (strengthScore < 5) {
      setError("Please satisfy all password complexity requirements.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    setSubmitting(true);
    try {
      const res = await resetPassword({
        token,
        new_password: newPassword,
        confirm_password: confirmPassword,
      });
      setDoneMessage(res.message);
      setTimeout(() => router.push("/login"), 2000);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Password reset failed.");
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
          <h1 className="text-2xl font-bold tracking-tight text-foreground">Set New Password</h1>
          <p className="text-xs text-muted-foreground">
            Choose a strong new password for your {t.app_title} account.
          </p>
        </div>

        <div className="bg-card border border-border rounded-2xl shadow-md p-6 sm:p-8 space-y-4">
          {error && (
            <div className="flex items-start gap-2 p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-600 dark:text-rose-400 text-xs font-medium">
              <AlertCircle size={15} className="shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          {doneMessage ? (
            <div className="space-y-4">
              <div className="flex items-start gap-2 p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-700 dark:text-emerald-400 text-xs font-medium">
                <CheckCircle2 size={16} className="shrink-0 mt-0.5" />
                <span>{doneMessage}</span>
              </div>
              <Link
                href="/login"
                className="block w-full text-center py-2.5 rounded-xl bg-[#f97316] hover:bg-[#ea580c] text-white font-semibold text-sm"
              >
                Proceed to Sign In
              </Link>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="space-y-4">
              <div className="space-y-1.5">
                <label className="text-xs font-semibold text-foreground block">New Password</label>
                <div className="relative flex items-center">
                  <Lock size={15} className="absolute left-3 text-muted-foreground" />
                  <input
                    type={showPw ? "text" : "password"}
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    placeholder="Enter new password"
                    className="w-full pl-9 pr-10 py-2.5 rounded-xl border border-border bg-muted/40 text-sm text-foreground focus:outline-none focus:border-[#f97316]"
                    required
                  />
                  <button
                    type="button"
                    onClick={() => setShowPw((v) => !v)}
                    className="absolute right-3 text-muted-foreground hover:text-foreground"
                  >
                    {showPw ? <EyeOff size={16} /> : <Eye size={16} />}
                  </button>
                </div>

                <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-[11px] pt-1">
                  {[
                    { ok: pwChecks.length, label: "8+ characters" },
                    { ok: pwChecks.upper, label: "Uppercase (A-Z)" },
                    { ok: pwChecks.lower, label: "Lowercase (a-z)" },
                    { ok: pwChecks.digit, label: "Number (0-9)" },
                    { ok: pwChecks.special, label: "Symbol (!@#...)" },
                  ].map((r) => (
                    <div
                      key={r.label}
                      className={`flex items-center gap-1.5 ${
                        r.ok ? "text-emerald-600 dark:text-emerald-400 font-medium" : "text-muted-foreground"
                      }`}
                    >
                      {r.ok ? <CheckCircle2 size={12} /> : <Circle size={12} />}
                      <span>{r.label}</span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="space-y-1.5">
                <label className="text-xs font-semibold text-foreground block">Confirm New Password</label>
                <div className="relative flex items-center">
                  <Lock size={15} className="absolute left-3 text-muted-foreground" />
                  <input
                    type={showConfirmPw ? "text" : "password"}
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    placeholder="Confirm new password"
                    className="w-full pl-9 pr-10 py-2.5 rounded-xl border border-border bg-muted/40 text-sm text-foreground focus:outline-none focus:border-[#f97316]"
                    required
                  />
                  <button
                    type="button"
                    onClick={() => setShowConfirmPw((v) => !v)}
                    className="absolute right-3 text-muted-foreground hover:text-foreground"
                  >
                    {showConfirmPw ? <EyeOff size={16} /> : <Eye size={16} />}
                  </button>
                </div>
              </div>

              <button
                type="submit"
                disabled={submitting}
                className="w-full py-2.5 rounded-xl bg-[#f97316] hover:bg-[#ea580c] disabled:opacity-60 text-white font-semibold text-sm flex items-center justify-center gap-2"
              >
                {submitting && <Loader2 size={16} className="animate-spin" />}
                <span>{submitting ? "Updating Password..." : "Update Password"}</span>
              </button>
            </form>
          )}
        </div>
      </div>

      <footer className="text-[11px] text-muted-foreground text-center py-2">
        {t.govt_footer}
      </footer>
    </div>
  );
}

export default function ResetPasswordPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen w-full flex items-center justify-center bg-background text-foreground">
          <Loader2 className="w-6 h-6 animate-spin text-orange-500" />
        </div>
      }
    >
      <ResetPasswordInner />
    </Suspense>
  );
}
