"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  Mail,
  Lock,
  Phone,
  Eye,
  EyeOff,
  Sun,
  Moon,
  ShieldCheck,
  KeyRound,
  AlertCircle,
  Loader2,
  ArrowLeft,
  RefreshCw,
} from "lucide-react";
import { MaharashtraEmblem } from "@/components/ui/MaharashtraEmblem";
import { useLanguage } from "@/context/LanguageContext";
import { useTheme } from "@/context/ThemeContext";
import { useAuth } from "@/context/AuthContext";
import {
  AuthCapabilities,
  fetchAuthConfig,
  loginWithGoogleToken,
  loginWithPassword,
  requestOtp,
  verifyOtp,
} from "@/lib/api";

declare global {
  interface Window {
    google?: {
      accounts?: {
        id?: {
          initialize: (opts: {
            client_id: string;
            callback: (res: { credential?: string }) => void;
          }) => void;
          renderButton: (el: HTMLElement, opts: Record<string, unknown>) => void;
          prompt: () => void;
        };
      };
    };
  }
}

const COUNTRY_CODES = [
  { code: "+91", label: "IN (+91)" },
  { code: "+1", label: "US (+1)" },
  { code: "+44", label: "UK (+44)" },
  { code: "+971", label: "UAE (+971)" },
  { code: "+65", label: "SG (+65)" },
  { code: "+61", label: "AU (+61)" },
];

function GoogleMark() {
  return (
    <svg viewBox="0 0 24 24" className="w-4 h-4 shrink-0" aria-hidden="true">
      <path
        fill="#4285F4"
        d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17Z"
      />
      <path
        fill="#34A853"
        d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24Z"
      />
      <path
        fill="#FBBC05"
        d="M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14Z"
      />
      <path
        fill="#EA4335"
        d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96Z"
      />
    </svg>
  );
}

function LoginPageInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const nextUrl = searchParams?.get("next") || "/chat";
  const oauthError = searchParams?.get("error");

  const { language, setLanguage, t } = useLanguage();
  const { isDark, toggleTheme } = useTheme();
  const { setAuthenticatedUser } = useAuth();

  const [authMode, setAuthMode] = useState<"password" | "otp">("password");
  const [authConfig, setAuthConfig] = useState<AuthCapabilities | null>(null);

  // Password Login State
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(true);

  // OTP Login State
  const [otpChannel, setOtpChannel] = useState<"email" | "sms">("email");
  const [otpIdentifier, setOtpIdentifier] = useState("");
  const [otpCountryCode, setOtpCountryCode] = useState("+91");
  const [otpStep, setOtpStep] = useState<"request" | "verify">("request");
  const [otpCode, setOtpCode] = useState("");
  const [maskedDest, setMaskedDest] = useState("");
  const [cooldown, setCooldown] = useState(0);
  const [otpNotice, setOtpNotice] = useState<string | null>(null);

  // Feedback State
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(oauthError || null);

  useEffect(() => {
    fetchAuthConfig().then(setAuthConfig).catch(() => {});
  }, []);

  // Load Google Identity Services button if client ID is configured without OAuth secret redirect
  useEffect(() => {
    if (!authConfig?.google_enabled || !authConfig.google_client_id || authConfig.google_oauth_code_enabled) {
      return;
    }
    const existing = document.getElementById("google-gsi-script");
    if (!existing) {
      const script = document.createElement("script");
      script.id = "google-gsi-script";
      script.src = "https://accounts.google.com/gsi/client";
      script.async = true;
      script.defer = true;
      script.onload = () => {
        if (window.google?.accounts?.id && authConfig.google_client_id) {
          window.google.accounts.id.initialize({
            client_id: authConfig.google_client_id,
            callback: async (resp) => {
              if (!resp.credential) return;
              setSubmitting(true);
              setError(null);
              try {
                const res = await loginWithGoogleToken(resp.credential);
                setAuthenticatedUser(res.user);
                router.replace(nextUrl);
              } catch (err: unknown) {
                setError(err instanceof Error ? err.message : "Google authentication failed.");
              } finally {
                setSubmitting(false);
              }
            },
          });
        }
      };
      document.body.appendChild(script);
    }
  }, [authConfig, nextUrl, router, setAuthenticatedUser]);

  // Countdown timer for OTP resend
  useEffect(() => {
    if (cooldown <= 0) return;
    const timer = setInterval(() => {
      setCooldown((prev) => (prev > 0 ? prev - 1 : 0));
    }, 1000);
    return () => clearInterval(timer);
  }, [cooldown]);

  const handlePasswordLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!email.trim() || !password) {
      setError("Please enter both your email address and password.");
      return;
    }
    setSubmitting(true);
    try {
      const res = await loginWithPassword({
        email: email.trim(),
        password,
        remember_me: rememberMe,
      });
      setAuthenticatedUser(res.user);
      router.replace(nextUrl);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Invalid email or password.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleRequestOtp = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    setError(null);
    setOtpNotice(null);
    if (!otpIdentifier.trim()) {
      setError(
        otpChannel === "email"
          ? "Please enter your registered email address."
          : "Please enter your registered mobile number."
      );
      return;
    }
    setSubmitting(true);
    try {
      const res = await requestOtp({
        identifier: otpIdentifier.trim(),
        channel: otpChannel,
        country_code: otpCountryCode,
      });
      setMaskedDest(res.masked_destination);
      setCooldown(res.cooldown_seconds || 60);
      setOtpNotice(res.message);
      setOtpStep("verify");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to dispatch OTP.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleVerifyOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (otpCode.trim().length < 6) {
      setError("Please enter the 6-digit verification code.");
      return;
    }
    setSubmitting(true);
    try {
      const res = await verifyOtp({
        identifier: otpIdentifier.trim(),
        channel: otpChannel,
        country_code: otpCountryCode,
        otp_code: otpCode.trim(),
        remember_me: rememberMe,
      });
      setAuthenticatedUser(res.user);
      router.replace(nextUrl);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "OTP verification failed.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleGoogleContinue = () => {
    setError(null);
    if (!authConfig?.google_enabled) {
      setError(
        "Google Login is not configured on this server yet. Please configure GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in backend .env."
      );
      return;
    }
    if (authConfig.google_oauth_code_enabled) {
      window.location.href = "/api/auth/google/login";
      return;
    }
    if (window.google?.accounts?.id) {
      window.google.accounts.id.prompt();
    } else {
      setError("Google Sign-In library is still loading. Please try again in a moment.");
    }
  };

  return (
    <div className="min-h-screen w-full bg-background text-foreground flex flex-col justify-between items-center p-4 sm:p-6 transition-colors">
      {/* Top Language & Theme Bar */}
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
          className="p-2 rounded-lg border border-border bg-card text-muted-foreground hover:text-foreground transition-colors shadow-2xs"
          title="Toggle Light/Dark Theme"
        >
          {isDark ? <Sun size={17} /> : <Moon size={17} />}
        </button>
      </div>

      {/* Center Login Card */}
      <div className="w-full max-w-md my-6 space-y-5">
        <div className="flex flex-col items-center text-center space-y-1.5">
          <MaharashtraEmblem size={60} className="mb-1" />
          <h1 className="text-2xl font-bold tracking-tight text-foreground">{t.app_title}</h1>
          <p className="text-xs text-muted-foreground">{t.app_subtitle}</p>
        </div>

        <div className="bg-card border border-border rounded-2xl shadow-md p-6 sm:p-8 space-y-5">
          {/* Login Method Selector Tabs */}
          <div className="grid grid-cols-2 p-1 rounded-xl bg-muted border border-border text-xs font-semibold">
            <button
              type="button"
              onClick={() => {
                setAuthMode("password");
                setError(null);
              }}
              className={`py-2 px-3 rounded-lg flex items-center justify-center gap-1.5 transition-all ${
                authMode === "password"
                  ? "bg-card text-foreground shadow-xs"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              <Lock size={13} />
              <span>Email & Password</span>
            </button>
            <button
              type="button"
              onClick={() => {
                setAuthMode("otp");
                setError(null);
              }}
              className={`py-2 px-3 rounded-lg flex items-center justify-center gap-1.5 transition-all ${
                authMode === "otp"
                  ? "bg-card text-foreground shadow-xs"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              <KeyRound size={13} />
              <span>OTP Sign In</span>
            </button>
          </div>

          {error && (
            <div className="flex items-start gap-2.5 p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-600 dark:text-rose-400 text-xs font-medium">
              <AlertCircle size={15} className="shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          {/* Option A: Email & Password */}
          {authMode === "password" && (
            <form onSubmit={handlePasswordLogin} className="space-y-4">
              <div className="space-y-1.5">
                <label htmlFor="login-email" className="text-xs font-semibold text-foreground block">
                  Email Address
                </label>
                <div className="relative flex items-center">
                  <Mail size={16} className="absolute left-3 text-muted-foreground" />
                  <input
                    id="login-email"
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="citizen@example.com"
                    className="w-full pl-9 pr-3 py-2.5 rounded-xl border border-border bg-muted/40 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:border-[#f97316] focus:ring-1 focus:ring-[#f97316]"
                    required
                  />
                </div>
              </div>

              <div className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <label htmlFor="login-password" className="text-xs font-semibold text-foreground">
                    {t.password}
                  </label>
                  <Link
                    href="/forgot-password"
                    className="text-xs font-medium text-[#f97316] hover:underline"
                  >
                    {t.forgot_password}
                  </Link>
                </div>
                <div className="relative flex items-center">
                  <Lock size={16} className="absolute left-3 text-muted-foreground" />
                  <input
                    id="login-password"
                    type={showPassword ? "text" : "password"}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder={t.password_placeholder}
                    className="w-full pl-9 pr-9 py-2.5 rounded-xl border border-border bg-muted/40 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:border-[#f97316] focus:ring-1 focus:ring-[#f97316]"
                    required
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    className="absolute right-3 text-muted-foreground hover:text-foreground"
                    aria-label={showPassword ? "Hide password" : "Show password"}
                  >
                    {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                  </button>
                </div>
              </div>

              <div className="flex items-center gap-2">
                <input
                  id="remember-pw"
                  type="checkbox"
                  checked={rememberMe}
                  onChange={(e) => setRememberMe(e.target.checked)}
                  className="w-4 h-4 rounded border-border accent-[#f97316] cursor-pointer"
                />
                <label htmlFor="remember-pw" className="text-xs font-medium text-muted-foreground cursor-pointer">
                  {t.remember_me}
                </label>
              </div>

              <button
                type="submit"
                disabled={submitting}
                className="w-full py-2.5 rounded-xl bg-[#f97316] hover:bg-[#ea580c] disabled:opacity-60 text-white font-semibold text-sm tracking-wide shadow-xs transition-all flex items-center justify-center gap-2"
              >
                {submitting && <Loader2 size={16} className="animate-spin" />}
                <span>{submitting ? "Signing In..." : t.login}</span>
              </button>
            </form>
          )}

          {/* Option B: OTP Authentication */}
          {authMode === "otp" && (
            <div className="space-y-4">
              {otpStep === "request" ? (
                <form onSubmit={handleRequestOtp} className="space-y-4">
                  {/* Channel selector */}
                  <div className="flex gap-2 text-xs">
                    <button
                      type="button"
                      onClick={() => {
                        setOtpChannel("email");
                        setOtpIdentifier("");
                        setError(null);
                      }}
                      className={`flex-1 py-2 px-3 rounded-xl border font-semibold flex items-center justify-center gap-1.5 transition-all ${
                        otpChannel === "email"
                          ? "border-[#f97316] bg-[#f97316]/10 text-[#f97316]"
                          : "border-border text-muted-foreground hover:text-foreground"
                      }`}
                    >
                      <Mail size={14} />
                      <span>Email OTP</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setOtpChannel("sms");
                        setOtpIdentifier("");
                        setError(null);
                      }}
                      className={`flex-1 py-2 px-3 rounded-xl border font-semibold flex items-center justify-center gap-1.5 transition-all ${
                        otpChannel === "sms"
                          ? "border-[#f97316] bg-[#f97316]/10 text-[#f97316]"
                          : "border-border text-muted-foreground hover:text-foreground"
                      }`}
                    >
                      <Phone size={14} />
                      <span>Mobile SMS OTP</span>
                    </button>
                  </div>

                  {otpChannel === "email" ? (
                    <div className="space-y-1.5">
                      <label htmlFor="otp-email" className="text-xs font-semibold text-foreground block">
                        Registered Email Address
                      </label>
                      <div className="relative flex items-center">
                        <Mail size={15} className="absolute left-3 text-muted-foreground" />
                        <input
                          id="otp-email"
                          type="email"
                          value={otpIdentifier}
                          onChange={(e) => setOtpIdentifier(e.target.value)}
                          placeholder="citizen@example.com"
                          className="w-full pl-9 pr-3 py-2.5 rounded-xl border border-border bg-muted/40 text-sm text-foreground focus:outline-none focus:border-[#f97316]"
                          required
                        />
                      </div>
                    </div>
                  ) : (
                    <div className="space-y-1.5">
                      <label htmlFor="otp-phone" className="text-xs font-semibold text-foreground block">
                        Registered Mobile Number
                      </label>
                      <div className="flex gap-2">
                        <select
                          aria-label="Country Code"
                          value={otpCountryCode}
                          onChange={(e) => setOtpCountryCode(e.target.value)}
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
                            id="otp-phone"
                            type="tel"
                            value={otpIdentifier}
                            onChange={(e) => setOtpIdentifier(e.target.value)}
                            placeholder="9876543210"
                            className="w-full pl-9 pr-3 py-2.5 rounded-xl border border-border bg-muted/40 text-sm text-foreground focus:outline-none focus:border-[#f97316]"
                            required
                          />
                        </div>
                      </div>
                    </div>
                  )}

                  <button
                    type="submit"
                    disabled={submitting}
                    className="w-full py-2.5 rounded-xl bg-[#f97316] hover:bg-[#ea580c] disabled:opacity-60 text-white font-semibold text-sm flex items-center justify-center gap-2 transition-all"
                  >
                    {submitting && <Loader2 size={16} className="animate-spin" />}
                    <span>{submitting ? "Sending OTP..." : "Send 6-Digit Verification Code"}</span>
                  </button>
                </form>
              ) : (
                <form onSubmit={handleVerifyOtp} className="space-y-4">
                  <div className="p-3 rounded-xl bg-muted/60 border border-border space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-bold text-foreground flex items-center gap-1.5">
                        <ShieldCheck size={15} className="text-[#f97316]" />
                        Verify One-Time Password
                      </span>
                      <button
                        type="button"
                        onClick={() => {
                          setOtpStep("request");
                          setOtpCode("");
                          setError(null);
                        }}
                        className="text-[11px] font-semibold text-[#f97316] hover:underline inline-flex items-center gap-1"
                      >
                        <ArrowLeft size={12} />
                        Change
                      </button>
                    </div>
                    <p className="text-[11px] text-muted-foreground">
                      {otpNotice || `Verification code sent to ${maskedDest}.`}{" "}
                      Expires in {authConfig?.otp_expiry_minutes ?? 5} minutes.
                    </p>
                  </div>

                  <div className="space-y-1.5">
                    <label htmlFor="otp-code-input" className="text-xs font-semibold text-foreground block">
                      Enter 6-Digit OTP
                    </label>
                    <input
                      id="otp-code-input"
                      type="text"
                      inputMode="numeric"
                      maxLength={6}
                      value={otpCode}
                      onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
                      placeholder="••••••"
                      className="w-full py-3 px-4 rounded-xl border border-border bg-muted/40 text-center text-xl font-mono font-bold tracking-[0.45em] text-foreground focus:outline-none focus:border-[#f97316]"
                      required
                    />
                  </div>

                  <div className="flex items-center justify-between text-xs">
                    <label className="flex items-center gap-1.5 text-muted-foreground cursor-pointer">
                      <input
                        type="checkbox"
                        checked={rememberMe}
                        onChange={(e) => setRememberMe(e.target.checked)}
                        className="w-3.5 h-3.5 rounded accent-[#f97316]"
                      />
                      <span>Keep me signed in</span>
                    </label>
                    <button
                      type="button"
                      disabled={cooldown > 0 || submitting}
                      onClick={() => handleRequestOtp()}
                      className="inline-flex items-center gap-1 font-semibold text-[#f97316] disabled:text-muted-foreground disabled:cursor-not-allowed"
                    >
                      <RefreshCw size={12} />
                      <span>{cooldown > 0 ? `Resend in ${cooldown}s` : "Resend OTP"}</span>
                    </button>
                  </div>

                  <button
                    type="submit"
                    disabled={submitting || otpCode.length < 6}
                    className="w-full py-2.5 rounded-xl bg-[#f97316] hover:bg-[#ea580c] disabled:opacity-60 text-white font-semibold text-sm flex items-center justify-center gap-2 transition-all"
                  >
                    {submitting && <Loader2 size={16} className="animate-spin" />}
                    <span>{submitting ? "Verifying..." : "Verify & Sign In"}</span>
                  </button>
                </form>
              )}
            </div>
          )}

          {/* Divider */}
          <div className="relative flex items-center justify-center">
            <div className="border-t border-border w-full" />
            <span className="bg-card px-3 text-[11px] font-semibold text-muted-foreground uppercase tracking-widest absolute">
              {t.or}
            </span>
          </div>

          {/* Option C: Continue with Google */}
          <button
            type="button"
            onClick={handleGoogleContinue}
            disabled={submitting}
            className="w-full py-2.5 px-4 rounded-xl border border-border bg-card hover:bg-muted text-foreground font-semibold text-xs sm:text-sm transition-all shadow-2xs flex items-center justify-center gap-2.5"
          >
            <GoogleMark />
            <span>Continue with Google</span>
          </button>

          {/* Sign Up Link */}
          <div className="pt-2 border-t border-border text-center text-xs text-muted-foreground">
            Don&apos;t have an account yet?{" "}
            <Link href="/signup" className="font-semibold text-[#f97316] hover:underline">
              Create an Account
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

export default function LoginPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen w-full flex items-center justify-center bg-background text-foreground">
          <Loader2 className="w-6 h-6 animate-spin text-orange-500" />
        </div>
      }
    >
      <LoginPageInner />
    </Suspense>
  );
}
