/**
 * GR Sarthi – Frontend API Client with Session Cookies & CSRF Protection.
 */

export interface AuthUser {
  id: number;
  username: string;
  email?: string | null;
  phone_number?: string | null;
  full_name?: string | null;
  auth_provider?: string;
  avatar_url?: string | null;
  is_email_verified?: boolean;
  preferences?: {
    preferred_language?: string;
    dark_mode?: boolean;
    [key: string]: unknown;
  };
  created_at?: string;
  last_login_at?: string | null;
}

export interface AuthCapabilities {
  google_enabled: boolean;
  google_client_id: string | null;
  google_oauth_code_enabled: boolean;
  email_otp_enabled: boolean;
  otp_expiry_minutes: number;
  otp_resend_cooldown_seconds: number;
}

export interface Citation {
  document_name: string;
  gr_number?: string;
  page_number: number;
  department?: string;
  excerpt: string;
  doc_id?: string;
  document_id?: number;
}

export interface ChatMessage {
  id?: number;
  role: "user" | "assistant";
  content: string;
  sources?: Citation[];
  related_questions?: string[];
  language?: string;
  response_time?: number;
  created_at?: string;
}

export interface AssociatedDocument {
  id?: number;
  doc_id: string;
  filename: string;
  title?: string;
  status: string;
  source_type: string;
  is_deleted: boolean;
  created_at?: string;
}

export interface Conversation {
  id: number;
  conversation_id: string;
  title: string;
  language: string;
  created_at?: string;
  updated_at?: string;
  messages?: ChatMessage[];
  associated_documents?: AssociatedDocument[];
}

export interface DocumentItem {
  id: number;
  doc_id: string;
  gr_number?: string;
  title?: string;
  title_mr?: string;
  department?: {
    id: number;
    name: string;
    name_mr?: string;
  };
  publication_date?: string;
  filename: string;
  file_size_bytes?: number;
  status: string;
  processing_stage?: string;
  indexing_status?: string;
  ocr_required?: boolean;
  error_message?: string;
  current_version?: number;
  total_pages: number;
  total_chunks: number;
  description?: string;
  language?: string;
  created_at?: string;
  updated_at?: string;
}

export interface SavedSummaryItem {
  id: number;
  doc_id: string;
  title: string;
  language: string;
  summary_type: string;
  summary_markdown: string;
  created_at?: string;
}

export interface DashboardStats {
  total_documents: number;
  indexed_documents: number;
  total_departments: number;
  total_chunks: number;
  total_conversations: number;
  recent_documents: DocumentItem[];
  departments: Array<{ id: number; name: string; name_mr?: string }>;
}

const API_BASE = "";

export function getCsrfToken(): string {
  if (typeof document === "undefined") return "";
  const prefix = "gr_sarthi_csrf=";
  const parts = document.cookie.split(";");
  for (const part of parts) {
    const trimmed = part.trim();
    if (trimmed.startsWith(prefix)) {
      return decodeURIComponent(trimmed.slice(prefix.length));
    }
  }
  return "";
}

export function buildAuthHeaders(extra?: HeadersInit, method: string = "GET"): Headers {
  const headers = new Headers(extra);
  const upperMethod = method.toUpperCase();
  if (!["GET", "HEAD", "OPTIONS"].includes(upperMethod)) {
    const csrf = getCsrfToken();
    if (csrf) {
      headers.set("X-CSRF-Token", csrf);
    }
  }
  return headers;
}

export async function apiFetch(
  path: string,
  init: RequestInit & { suppressUnauthorizedEvent?: boolean } = {}
): Promise<Response> {
  const { suppressUnauthorizedEvent, ...rest } = init;
  const method = (rest.method || "GET").toUpperCase();
  const headers = buildAuthHeaders(rest.headers, method);

  const res = await fetch(`${API_BASE}${path}`, {
    ...rest,
    headers,
    credentials: "include",
  });

  if (res.status === 401 && !suppressUnauthorizedEvent && typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent("gr-sarthi-unauthorized"));
  }
  return res;
}

async function parseError(res: Response, fallback: string): Promise<string> {
  try {
    const data = await res.json();
    if (typeof data?.detail === "string") return data.detail;
    if (typeof data?.error === "string") return data.error;
    if (Array.isArray(data?.detail) && data.detail[0]?.msg) return data.detail[0].msg;
  } catch {
    // ignore JSON parse failure
  }
  return fallback;
}

// ── Authentication Endpoints ────────────────────────────────────────

export async function fetchAuthConfig(): Promise<AuthCapabilities> {
  const res = await apiFetch("/api/auth/config", { suppressUnauthorizedEvent: true });
  if (!res.ok) {
    return {
      google_enabled: false,
      google_client_id: null,
      google_oauth_code_enabled: false,
      email_otp_enabled: false,
      otp_expiry_minutes: 5,
      otp_resend_cooldown_seconds: 60,
    };
  }
  return res.json();
}

export async function signupUser(payload: {
  full_name: string;
  email: string;
  phone_number?: string;
  country_code?: string;
  password: string;
  confirm_password: string;
}): Promise<{ user: AuthUser; message: string }> {
  const res = await apiFetch("/api/auth/signup", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    suppressUnauthorizedEvent: true,
  });
  if (!res.ok) throw new Error(await parseError(res, "Registration failed"));
  return res.json();
}

export async function loginWithPassword(payload: {
  email: string;
  password: string;
  remember_me: boolean;
}): Promise<{ user: AuthUser }> {
  const res = await apiFetch("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    suppressUnauthorizedEvent: true,
  });
  if (!res.ok) throw new Error(await parseError(res, "Invalid email or password"));
  return res.json();
}

export async function requestOtp(payload: {
  identifier: string;
  channel?: "email";
}): Promise<{
  masked_destination: string;
  expires_in_seconds: number;
  cooldown_seconds: number;
  message: string;
}> {
  const res = await apiFetch("/api/auth/otp/request", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ identifier: payload.identifier, channel: "email" }),
    suppressUnauthorizedEvent: true,
  });
  if (!res.ok) throw new Error(await parseError(res, "Could not send verification code"));
  return res.json();
}

export async function verifyOtp(payload: {
  identifier: string;
  channel?: "email";
  otp_code: string;
  remember_me?: boolean;
}): Promise<{ user: AuthUser }> {
  const res = await apiFetch("/api/auth/otp/verify", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      identifier: payload.identifier,
      channel: "email",
      otp_code: payload.otp_code,
      remember_me: payload.remember_me ?? false,
    }),
    suppressUnauthorizedEvent: true,
  });
  if (!res.ok) throw new Error(await parseError(res, "Invalid or expired OTP"));
  return res.json();
}

export async function loginWithGoogleToken(idToken: string): Promise<{ user: AuthUser }> {
  const res = await apiFetch("/api/auth/google", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ id_token: idToken, remember_me: true }),
    suppressUnauthorizedEvent: true,
  });
  if (!res.ok) throw new Error(await parseError(res, "Google login failed"));
  return res.json();
}

export async function forgotPassword(email: string): Promise<{ message: string }> {
  const res = await apiFetch("/api/auth/forgot-password", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email }),
    suppressUnauthorizedEvent: true,
  });
  if (!res.ok) throw new Error(await parseError(res, "Password reset request failed"));
  return res.json();
}

export async function resetPassword(payload: {
  token: string;
  new_password: string;
  confirm_password: string;
}): Promise<{ message: string }> {
  const res = await apiFetch("/api/auth/reset-password", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    suppressUnauthorizedEvent: true,
  });
  if (!res.ok) throw new Error(await parseError(res, "Failed to reset password"));
  return res.json();
}

export async function fetchCurrentUser(): Promise<{
  user: AuthUser;
  stats: { total_documents: number; indexed_documents: number; total_conversations: number };
} | null> {
  const res = await apiFetch("/api/auth/me", { suppressUnauthorizedEvent: true });
  if (!res.ok) return null;
  return res.json();
}

export async function updateCurrentUserProfile(payload: {
  full_name?: string;
  preferences?: Record<string, unknown>;
}): Promise<{ user: AuthUser }> {
  const res = await apiFetch("/api/auth/me", {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await parseError(res, "Failed to update profile"));
  return res.json();
}

export async function logoutUser(): Promise<void> {
  await apiFetch("/api/auth/logout", {
    method: "POST",
    suppressUnauthorizedEvent: true,
  });
}

// ── Health & Dashboard Endpoints ────────────────────────────────────

export async function fetchHealth(): Promise<{ status: string; components: Record<string, string> }> {
  const res = await apiFetch("/api/health", { suppressUnauthorizedEvent: true });
  return res.json();
}

export async function fetchDashboardStats(): Promise<DashboardStats> {
  const res = await apiFetch("/api/documents/stats");
  if (!res.ok) throw new Error("Failed to load dashboard statistics");
  return res.json();
}

// ── Document Endpoints ──────────────────────────────────────────────

export interface FetchDocumentsParams {
  search?: string;
  departmentId?: number;
  status?: string;
  language?: string;
  dateFrom?: string;
  dateTo?: string;
  sortBy?: "created_at" | "title" | "name" | "doc_id";
  sortOrder?: "asc" | "desc";
}

export async function fetchDocuments(
  searchOrParams?: string | FetchDocumentsParams,
  departmentId?: number
): Promise<{ documents: DocumentItem[]; total: number }> {
  const params = new URLSearchParams();

  if (typeof searchOrParams === "string") {
    if (searchOrParams) params.append("search", searchOrParams);
    if (departmentId) params.append("department_id", departmentId.toString());
  } else if (searchOrParams) {
    if (searchOrParams.search) params.append("search", searchOrParams.search);
    if (searchOrParams.departmentId) params.append("department_id", searchOrParams.departmentId.toString());
    if (searchOrParams.status) params.append("status", searchOrParams.status);
    if (searchOrParams.language) params.append("language", searchOrParams.language);
    if (searchOrParams.dateFrom) params.append("date_from", searchOrParams.dateFrom);
    if (searchOrParams.dateTo) params.append("date_to", searchOrParams.dateTo);
    if (searchOrParams.sortBy) params.append("sort_by", searchOrParams.sortBy);
    if (searchOrParams.sortOrder) params.append("sort_order", searchOrParams.sortOrder);
  }

  const res = await apiFetch(`/api/documents?${params.toString()}`);
  if (!res.ok) throw new Error("Failed to fetch documents");
  return res.json();
}

export async function fetchDocument(docId: string): Promise<DocumentItem> {
  const res = await apiFetch(`/api/documents/${docId}`);
  if (!res.ok) throw new Error("Document not found");
  return res.json();
}

export async function uploadDocument(
  file: File,
  wait: boolean = false
): Promise<{
  doc_id: string;
  filename: string;
  status: string;
  processing_stage?: string;
  indexing_status?: string;
  duplicate?: boolean;
  message: string;
}> {
  const formData = new FormData();
  formData.append("file", file);

  const res = await apiFetch(`/api/documents/upload?wait=${wait}`, {
    method: "POST",
    body: formData,
  });

  if (!res.ok) {
    throw new Error(await parseError(res, "File upload failed"));
  }

  return res.json();
}

export async function reindexDocument(docId: string): Promise<{ status: string; doc_id: string; message: string }> {
  const res = await apiFetch(`/api/documents/${docId}/reindex`, {
    method: "POST",
  });
  if (!res.ok) throw new Error("Failed to reprocess document");
  return res.json();
}

export async function deleteDocument(docId: string): Promise<void> {
  const res = await apiFetch(`/api/documents/${docId}`, {
    method: "DELETE",
  });
  if (!res.ok) throw new Error("Failed to delete document");
}

// ── Conversations, Summarizer & Comparison Endpoints ────────────────

export async function fetchConversations(): Promise<Conversation[]> {
  const res = await apiFetch("/api/conversations");
  if (!res.ok) return [];
  return res.json();
}

export async function fetchConversation(convId: string): Promise<Conversation> {
  const res = await apiFetch(`/api/conversations/${convId}`);
  if (!res.ok) throw new Error("Conversation not found");
  return res.json();
}

export async function renameConversation(convId: string, title: string): Promise<Conversation> {
  const res = await apiFetch(`/api/conversations/${convId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title }),
  });
  if (!res.ok) throw new Error("Failed to rename conversation");
  return res.json();
}

export async function deleteConversation(convId: string): Promise<void> {
  await apiFetch(`/api/conversations/${convId}`, { method: "DELETE" });
}

export async function summarizeDocument(
  docId: string,
  language: string = "mr",
  summaryType: "short" | "detailed" | "section_wise" = "detailed"
): Promise<{ summary_markdown: string; title?: string; language?: string }> {
  const res = await apiFetch("/api/summarize", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ doc_id: docId, language, summary_type: summaryType }),
  });
  if (!res.ok) throw new Error(await parseError(res, "Failed to generate summary"));
  return res.json();
}

export async function fetchSavedSummaries(docId?: string): Promise<SavedSummaryItem[]> {
  const qs = docId ? `?doc_id=${encodeURIComponent(docId)}` : "";
  const res = await apiFetch(`/api/summarize/saved${qs}`);
  if (!res.ok) return [];
  const data = await res.json();
  return data.summaries || [];
}

export async function saveSummary(payload: {
  doc_id: string;
  title: string;
  language: string;
  summary_type: string;
  summary_markdown: string;
}): Promise<SavedSummaryItem> {
  const res = await apiFetch("/api/summarize/saved", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await parseError(res, "Failed to save summary"));
  return res.json();
}

export async function deleteSavedSummary(summaryId: number): Promise<void> {
  const res = await apiFetch(`/api/summarize/saved/${summaryId}`, {
    method: "DELETE",
  });
  if (!res.ok) throw new Error("Failed to delete saved summary");
}

export async function compareDocuments(docIds: string[], language: string = "mr"): Promise<{ comparison_markdown: string }> {
  const res = await apiFetch("/api/compare", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ doc_ids: docIds, language }),
  });
  if (!res.ok) throw new Error(await parseError(res, "Failed to generate comparison"));
  return res.json();
}

export async function fetchSuggestions(language: string = "mr", conversationId?: string): Promise<string[]> {
  const params = new URLSearchParams({ language });
  if (conversationId) params.append("conversation_id", conversationId);
  try {
    const res = await apiFetch(`/api/suggestions?${params.toString()}`);
    if (!res.ok) return [];
    const data = await res.json();
    return data.suggestions || [];
  } catch {
    return [];
  }
}
