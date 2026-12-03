"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  User,
  Mail,
  Phone,
  Lock,
  Eye,
  EyeOff,
  Sun,
  Moon,
  CheckCircle2,
  Circle,
  Loader2,
  AlertCircle,
} from "lucide-react";
import { MaharashtraEmblem } from "@/components/ui/MaharashtraEmblem";
import { useLanguage } from "@/context/LanguageContext";
import { useTheme } from "@/context/ThemeContext";
import { useAuth } from "@/context/AuthContext";
import { signupUser } from "@/lib/api";

const COUNTRY_CODES = [
  { code: "+91", label: "IN (+91)" },
  { code: "+1", label: "US/CA (+1)" },
  { code: "+44", label: "UK (+44)" },
  { code: "+971", label: "UAE (+971)" },
  { code: "+65", label: "SG (+65)" },
  { code: "+61", label: "AU (+61)" },
];

export default function SignUpPage() {
  const router = useRouter();
  const { language, setLanguage, t } = useLanguage();
  const { isDark, toggleTheme } = useTheme();
  const { setAuthenticatedUser } = useAuth();

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [countryCode, setCountryCode] = useState("+91");
  const [phoneNumber, setPhoneNumber] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  const pwChecks = useMemo(() => {
    return {
      length: password.length >= 8,
      upper: /[A-Z]/.test(password),
      lower: /[a-z]/.test(password),
      digit: /\d/.test(password),
      special: /[!@#$%^&*()_+\-=\[\]{};':"\\|,.<>/?`~]/.test(password),
    };
  }, [password]);

  const strengthScore = Object.values(pwChecks).filter(Boolean).length;

  const validate = (): boolean => {
    const errs: Record<string, string> = {};
    if (fullName.trim().length < 2) {
      errs.fullName = "Full name must be at least 2 characters.";
    }
    const emailPattern = /^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$/;
    if (!emailPattern.test(email.trim())) {
      errs.email = "Please enter a valid email address.";
    }
    const digits = phoneNumber.replace(/\D/g, "");
    if (digits.length > 0) {
      if (digits.length < 7 || digits.length > 15) {
        errs.phoneNumber = "Please enter a valid mobile number (7–15 digits).";
      } else if (countryCode === "+91" && digits.length !== 10) {
        errs.phoneNumber = "Indian mobile numbers must be 10 digits.";
      }
    }
    if (strengthScore < 5) {
      errs.password = "Password must meet all security requirements below.";
    }
    if (password !== confirmPassword) {
      errs.confirmPassword = "Passwords do not match.";
    }
    setFieldErrors(errs);
    return Object.keys(errs).length === 0;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!validate()) return;

    setSubmitting(true);
    try {
      const res = await signupUser({
        full_name: fullName.trim(),
        email: email.trim(),
        phone_number: phoneNumber.trim() || undefined,
        country_code: phoneNumber.trim() ? countryCode : undefined,
        password,
        confirm_password: confirmPassword,
      });
      setAuthenticatedUser(res.user);
      router.replace("/chat");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not complete sign up.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen w-full bg-background text-foreground flex flex-col justify-between items-center p-4 sm:p-6 transition-colors">
      {/* Top Bar */}
      <div className="w-full max-w-7xl flex justify-end items-center gap-3">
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
          className="p-2 rounded-lg border border-border bg-card text-muted-foreground hover:text-foreground transition-colors"
          title="Toggle Theme"
        >
          {isDark ? <Sun size={17} /> : <Moon size={17} />}
        </button>
      </div>

      {/* Center Sign Up Card */}
      <div className="w-full max-w-lg my-6 space-y-5">
        <div className="flex flex-col items-center text-center space-y-1.5">
          <MaharashtraEmblem size={56} className="mb-1" />
          <h1 className="text-2xl font-bold tracking-tight text-foreground">
            Create Your {t.app_title} Account
          </h1>
          <p className="text-xs text-muted-foreground">
            Register for secure access to Maharashtra Government Resolutions, summaries, and personal document library.
          </p>
        </div>

        <div className="bg-card border border-border rounded-2xl shadow-md p-6 sm:p-8 space-y-5">
          {error && (
            <div className="flex items-start gap-2.5 p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-600 dark:text-rose-400 text-xs font-medium">
              <AlertCircle size={16} className="shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} noValidate className="space-y-4">
            {/* Full Name */}
            <div className="space-y-1">
              <label htmlFor="signup-name" className="text-xs font-semibold text-foreground block">
                Full Name <span className="text-rose-500">*</span>
              </label>
              <div className="relative flex items-center">
                <User size={15} className="absolute left-3 text-muted-foreground" />
                <input
                  id="signup-name"
                  type="text"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="e.g. Aarav Deshmukh"
                  className="w-full pl-9 pr-3 py-2.5 rounded-xl border border-border bg-muted/40 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:border-[#f97316] focus:ring-1 focus:ring-[#f97316]"
                  required
                />
              </div>
              {fieldErrors.fullName && (
                <p className="text-[11px] text-rose-500 font-medium">{fieldErrors.fullName}</p>
              )}
            </div>

            {/* Email */}
            <div className="space-y-1">
              <label htmlFor="signup-email" className="text-xs font-semibold text-foreground block">
                Email Address <span className="text-rose-500">*</span>
              </label>
              <div className="relative flex items-center">
                <Mail size={15} className="absolute left-3 text-muted-foreground" />
                <input
                  id="signup-email"
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@example.com"
                  className="w-full pl-9 pr-3 py-2.5 rounded-xl border border-border bg-muted/40 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:border-[#f97316] focus:ring-1 focus:ring-[#f97316]"
                  required
                />
              </div>
              {fieldErrors.email && (
                <p className="text-[11px] text-rose-500 font-medium">{fieldErrors.email}</p>
              )}
            </div>

            {/* Mobile Number (Optional) */}
            <div className="space-y-1">
              <label htmlFor="signup-phone" className="text-xs font-semibold text-foreground block">
                Mobile Number <span className="text-muted-foreground font-normal">(Optional)</span>
              </label>
              <div className="flex gap-2">
                <select
                  aria-label="Country Code"
                  value={countryCode}
                  onChange={(e) => setCountryCode(e.target.value)}
                  className="w-28 px-2.5 py-2.5 rounded-xl border border-border bg-muted/40 text-xs font-semibold text-foreground focus:outline-none focus:border-[#f97316]"
                >
                  {COUNTRY_CODES.map((c) => (
                    <option key={c.code} value={c.code}>
                      {c.label}
                    </option>
                  ))}
                </select>
                <div className="relative flex items-center flex-1">
                  <Phone size={15} className="absolute left-3 text-muted-foreground" />
                  <input
                    id="signup-phone"
                    type="tel"
                    value={phoneNumber}
                    onChange={(e) => setPhoneNumber(e.target.value)}
                    placeholder="9876543210"
                    className="w-full pl-9 pr-3 py-2.5 rounded-xl border border-border bg-muted/40 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:border-[#f97316] focus:ring-1 focus:ring-[#f97316]"
                  />
                </div>
              </div>
              {fieldErrors.phoneNumber && (
                <p className="text-[11px] text-rose-500 font-medium">{fieldErrors.phoneNumber}</p>
              )}
            </div>

            {/* Password */}
            <div className="space-y-1.5">
              <label htmlFor="signup-password" className="text-xs font-semibold text-foreground block">
                Password <span className="text-rose-500">*</span>
              </label>
              <div className="relative flex items-center">
                <Lock size={15} className="absolute left-3 text-muted-foreground" />
                <input
                  id="signup-password"
                  type={showPassword ? "text" : "password"}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Create a strong password"
                  className="w-full pl-9 pr-10 py-2.5 rounded-xl border border-border bg-muted/40 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:border-[#f97316] focus:ring-1 focus:ring-[#f97316]"
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  className="absolute right-3 text-muted-foreground hover:text-foreground"
                  aria-label={showPassword ? "Hide password" : "Show password"}
                >
                  {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
              {fieldErrors.password && (
                <p className="text-[11px] text-rose-500 font-medium">{fieldErrors.password}</p>
              )}

              {/* Strength meter & checklist */}
              <div className="pt-1 space-y-2">
                <div className="flex gap-1 h-1.5">
                  {[1, 2, 3, 4, 5].map((step) => (
                    <div
                      key={step}
                      className={`flex-1 rounded-full transition-colors ${
                        strengthScore >= step
                          ? strengthScore <= 2
                            ? "bg-rose-500"
                            : strengthScore <= 4
                            ? "bg-amber-500"
                            : "bg-emerald-500"
                          : "bg-muted"
                      }`}
                    />
                  ))}
                </div>
                <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-[11px]">
                  {[
                    { ok: pwChecks.length, label: "8+ characters" },
                    { ok: pwChecks.upper, label: "Uppercase letter (A-Z)" },
                    { ok: pwChecks.lower, label: "Lowercase letter (a-z)" },
                    { ok: pwChecks.digit, label: "Number (0-9)" },
                    { ok: pwChecks.special, label: "Special symbol (!@#...)" },
                  ].map((rule) => (
                    <div
                      key={rule.label}
                      className={`flex items-center gap-1.5 ${
                        rule.ok ? "text-emerald-600 dark:text-emerald-400 font-medium" : "text-muted-foreground"
                      }`}
                    >
                      {rule.ok ? <CheckCircle2 size={12} /> : <Circle size={12} />}
                      <span>{rule.label}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* Confirm Password */}
            <div className="space-y-1">
              <label htmlFor="signup-confirm-password" className="text-xs font-semibold text-foreground block">
                Confirm Password <span className="text-rose-500">*</span>
              </label>
              <div className="relative flex items-center">
                <Lock size={15} className="absolute left-3 text-muted-foreground" />
                <input
                  id="signup-confirm-password"
                  type={showConfirmPassword ? "text" : "password"}
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  placeholder="Re-enter password"
                  className="w-full pl-9 pr-10 py-2.5 rounded-xl border border-border bg-muted/40 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:border-[#f97316] focus:ring-1 focus:ring-[#f97316]"
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowConfirmPassword((v) => !v)}
                  className="absolute right-3 text-muted-foreground hover:text-foreground"
                  aria-label={showConfirmPassword ? "Hide confirm password" : "Show confirm password"}
                >
                  {showConfirmPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
              {fieldErrors.confirmPassword && (
                <p className="text-[11px] text-rose-500 font-medium">{fieldErrors.confirmPassword}</p>
              )}
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full py-2.5 rounded-xl bg-[#f97316] hover:bg-[#ea580c] disabled:opacity-60 text-white font-semibold text-sm shadow-xs transition-all flex items-center justify-center gap-2"
            >
              {submitting && <Loader2 size={16} className="animate-spin" />}
              <span>{submitting ? "Creating Account..." : "Create Account"}</span>
            </button>
          </form>

          <div className="pt-2 border-t border-border flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
            <span>
              Already registered?{" "}
              <Link href="/login" className="font-semibold text-[#f97316] hover:underline">
                Sign In
              </Link>
            </span>
            <Link href="/forgot-password" className="font-medium text-[#f97316] hover:underline">
              Forgot Password?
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
