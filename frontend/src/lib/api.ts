/**
 * GR Sarthi – Frontend API Client.
 */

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

export async function fetchHealth(): Promise<{ status: string; components: Record<string, string> }> {
  const res = await fetch(`${API_BASE}/api/health`);
  return res.json();
}

export async function fetchDashboardStats(): Promise<DashboardStats> {
  const res = await fetch(`${API_BASE}/api/documents/stats`);
  if (!res.ok) throw new Error("Failed to load dashboard statistics");
  return res.json();
}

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

  const res = await fetch(`${API_BASE}/api/documents?${params.toString()}`);
  if (!res.ok) throw new Error("Failed to fetch documents");
  return res.json();
}

export async function fetchDocument(docId: string): Promise<DocumentItem> {
  const res = await fetch(`${API_BASE}/api/documents/${docId}`);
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

  const res = await fetch(`${API_BASE}/api/documents/upload?wait=${wait}`, {
    method: "POST",
    body: formData,
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: "Upload failed" }));
    throw new Error(err.error || err.detail || "File upload failed");
  }

  return res.json();
}

export async function reindexDocument(docId: string): Promise<{ status: string; doc_id: string; message: string }> {
  const res = await fetch(`${API_BASE}/api/documents/${docId}/reindex`, {
    method: "POST",
  });
  if (!res.ok) throw new Error("Failed to reprocess document");
  return res.json();
}

export async function deleteDocument(docId: string): Promise<void> {
  const res = await fetch(`${API_BASE}/api/documents/${docId}`, {
    method: "DELETE",
  });
  if (!res.ok) throw new Error("Failed to delete document");
}

export async function fetchConversations(): Promise<Conversation[]> {
  const res = await fetch(`${API_BASE}/api/conversations`);
  if (!res.ok) return [];
  return res.json();
}

export async function fetchConversation(convId: string): Promise<Conversation> {
  const res = await fetch(`${API_BASE}/api/conversations/${convId}`);
  if (!res.ok) throw new Error("Conversation not found");
  return res.json();
}

export async function renameConversation(convId: string, title: string): Promise<Conversation> {
  const res = await fetch(`${API_BASE}/api/conversations/${convId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title }),
  });
  if (!res.ok) throw new Error("Failed to rename conversation");
  return res.json();
}

export async function deleteConversation(convId: string): Promise<void> {
  await fetch(`${API_BASE}/api/conversations/${convId}`, { method: "DELETE" });
}

export async function summarizeDocument(
  docId: string,
  language: string = "mr",
  summaryType: "short" | "detailed" | "section_wise" = "detailed"
): Promise<{ summary_markdown: string; title?: string }> {
  const res = await fetch(`${API_BASE}/api/summarize`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ doc_id: docId, language, summary_type: summaryType }),
  });
  if (!res.ok) throw new Error("Failed to generate summary");
  return res.json();
}

export async function compareDocuments(docIds: string[], language: string = "mr"): Promise<{ comparison_markdown: string }> {
  const res = await fetch(`${API_BASE}/api/compare`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ doc_ids: docIds, language }),
  });
  if (!res.ok) throw new Error("Failed to generate comparison");
  return res.json();
}

export async function fetchSuggestions(language: string = "mr", conversationId?: string): Promise<string[]> {
  const params = new URLSearchParams({ language });
  if (conversationId) params.append("conversation_id", conversationId);
  try {
    const res = await fetch(`${API_BASE}/api/suggestions?${params.toString()}`);
    if (!res.ok) return [];
    const data = await res.json();
    return data.suggestions || [];
  } catch {
    return [];
  }
}
