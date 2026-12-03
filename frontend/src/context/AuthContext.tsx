"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { AuthUser, fetchCurrentUser, logoutUser } from "@/lib/api";

interface UserStats {
  total_documents: number;
  indexed_documents: number;
  total_conversations: number;
}

interface AuthContextValue {
  user: AuthUser | null;
  stats: UserStats | null;
  loading: boolean;
  refreshUser: () => Promise<AuthUser | null>;
  setAuthenticatedUser: (user: AuthUser) => void;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

const PUBLIC_AUTH_ROUTES = new Set(["/login", "/signup", "/forgot-password", "/reset-password"]);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [stats, setStats] = useState<UserStats | null>(null);
  const [loading, setLoading] = useState(true);
  const pathname = usePathname();
  const router = useRouter();

  const refreshUser = useCallback(async (): Promise<AuthUser | null> => {
    try {
      const res = await fetchCurrentUser();
      if (res?.user) {
        setUser(res.user);
        setStats(res.stats);
        return res.user;
      }
      setUser(null);
      setStats(null);
      return null;
    } catch {
      setUser(null);
      setStats(null);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshUser();
  }, [refreshUser]);

  // Listen for 401 session expiration events from apiFetch
  useEffect(() => {
    const handleUnauthorized = () => {
      setUser(null);
      setStats(null);
      if (!PUBLIC_AUTH_ROUTES.has(pathname || "")) {
        router.replace(`/login?next=${encodeURIComponent(pathname || "/chat")}`);
      }
    };
    window.addEventListener("gr-sarthi-unauthorized", handleUnauthorized);
    return () => window.removeEventListener("gr-sarthi-unauthorized", handleUnauthorized);
  }, [pathname, router]);

  // Client route protection & authenticated redirect away from login/signup
  useEffect(() => {
    if (loading) return;
    const current = pathname || "/";
    const isPublic = PUBLIC_AUTH_ROUTES.has(current);

    if (!user && !isPublic) {
      const nextParam = current && current !== "/" ? `?next=${encodeURIComponent(current)}` : "";
      router.replace(`/login${nextParam}`);
    } else if (user && (current === "/login" || current === "/signup")) {
      router.replace("/chat");
    }
  }, [loading, user, pathname, router]);

  const setAuthenticatedUser = useCallback((nextUser: AuthUser) => {
    setUser(nextUser);
    setLoading(false);
    // Fetch fresh per-user stats in background
    fetchCurrentUser()
      .then((res) => {
        if (res?.stats) setStats(res.stats);
      })
      .catch(() => {});
  }, []);

  const logout = useCallback(async () => {
    try {
      await logoutUser();
    } finally {
      setUser(null);
      setStats(null);
      router.replace("/login");
    }
  }, [router]);

  return (
    <AuthContext.Provider
      value={{
        user,
        stats,
        loading,
        refreshUser,
        setAuthenticatedUser,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within AuthProvider");
  }
  return ctx;
}
