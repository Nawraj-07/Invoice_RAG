import { API_URL } from "./apiConfig";
import { authHeaders, getApiKey } from "./auth";

export type ProcessingMode = "di" | "conversion" | "both";

export type UploadedDocument = {
  id: number;
  scope: string;
  processing_mode?: ProcessingMode | string;
  client_id?: number | null;
  original_filename: string;
  mime_type: string;
  size_bytes: number;
  page_count?: number | null;
  classification?: string | null;
  status: string;
  error_message?: string | null;
  expires_at?: string | null;
  created_at?: string | null;
  job_id?: number;
  task_id?: string;
  conversion_job_id?: number | null;
  conversion_task_id?: string | null;
};

export type DocumentDetails = {
  document: UploadedDocument;
  jobs: Array<{
    id: number;
    stage: string;
    status: string;
    error?: string | null;
    celery_task_id?: string | null;
  }>;
};

export type DocMode = "ask" | "summarise" | "analyse" | "compare" | "risk";

async function parseError(response: Response): Promise<string> {
  const text = await response.text();
  try {
    const json = JSON.parse(text) as { detail?: string };
    if (json.detail) return String(json.detail);
  } catch {
    /* ignore */
  }
  return text || `Request failed (${response.status})`;
}

export async function ensureServerConversation(
  title: string,
): Promise<string | null> {
  const response = await fetch(`${API_URL}/conversations`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ title }),
  });
  if (!response.ok) throw new Error(await parseError(response));
  const data = (await response.json()) as { id: string };
  return data.id;
}

export async function listDocuments(params: {
  scope?: string;
  conversationId?: string | null;
  clientId?: number | null;
}): Promise<UploadedDocument[]> {
  const qs = new URLSearchParams();
  if (params.scope) qs.set("scope", params.scope);
  if (params.conversationId) qs.set("conversation_id", params.conversationId);
  if (params.clientId != null) qs.set("client_id", String(params.clientId));
  const response = await fetch(`${API_URL}/documents?${qs}`, {
    headers: authHeaders(),
  });
  if (!response.ok) throw new Error(await parseError(response));
  const data = (await response.json()) as { documents: UploadedDocument[] };
  return data.documents || [];
}

export async function getDocument(id: number): Promise<DocumentDetails> {
  const response = await fetch(`${API_URL}/documents/${id}`, {
    headers: authHeaders(),
  });
  if (!response.ok) throw new Error(await parseError(response));
  return response.json();
}

/**
 * Multipart upload with XHR progress (fetch cannot report upload %).
 */
export function uploadDocumentsWithProgress(options: {
  files: File[];
  scope: "chat" | "client";
  conversationId?: string | null;
  clientId?: number | null;
  processingMode?: ProcessingMode;
  onProgress?: (percent: number) => void;
}): Promise<UploadedDocument[]> {
  const form = new FormData();
  for (const file of options.files) form.append("files", file);
  form.append("scope", options.scope);
  form.append("processing_mode", options.processingMode || "di");
  if (options.scope === "chat" && options.conversationId) {
    form.append("conversation_id", options.conversationId);
  }
  if (options.scope === "client" && options.clientId != null) {
    form.append("client_id", String(options.clientId));
  }

  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_URL}/documents/upload`);
    const key = getApiKey();
    if (key) xhr.setRequestHeader("Authorization", `Bearer ${key}`);

    xhr.upload.onprogress = (event) => {
      if (!event.lengthComputable || !options.onProgress) return;
      const pct = Math.max(
        0,
        Math.min(100, Math.round((event.loaded / event.total) * 100)),
      );
      options.onProgress(pct);
    };

    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          const data = JSON.parse(xhr.responseText) as {
            documents: UploadedDocument[];
          };
          options.onProgress?.(100);
          resolve(data.documents || []);
        } catch {
          reject(new Error("Invalid upload response"));
        }
        return;
      }
      let detail = xhr.responseText || `Upload failed (${xhr.status})`;
      try {
        const json = JSON.parse(xhr.responseText) as { detail?: string };
        if (json.detail) detail = String(json.detail);
      } catch {
        /* ignore */
      }
      reject(new Error(detail));
    };

    xhr.onerror = () => reject(new Error("Network error during upload"));
    xhr.send(form);
  });
}

export async function uploadDocuments(options: {
  files: FileList | File[];
  scope: "chat" | "client";
  conversationId?: string | null;
  clientId?: number | null;
  processingMode?: ProcessingMode;
  onProgress?: (percent: number) => void;
}): Promise<UploadedDocument[]> {
  return uploadDocumentsWithProgress({
    files: Array.from(options.files),
    scope: options.scope,
    conversationId: options.conversationId,
    clientId: options.clientId,
    processingMode: options.processingMode,
    onProgress: options.onProgress,
  });
}

export async function promoteDocumentToDi(
  documentId: number,
): Promise<{ promoted: boolean; reason?: string }> {
  const response = await fetch(`${API_URL}/documents/${documentId}/promote-to-di`, {
    method: "POST",
    headers: authHeaders(),
  });
  if (!response.ok) throw new Error(await parseError(response));
  return response.json();
}

export async function deleteDocument(id: number): Promise<void> {
  const response = await fetch(`${API_URL}/documents/${id}`, {
    method: "DELETE",
    headers: authHeaders(),
  });
  if (!response.ok) throw new Error(await parseError(response));
}

export async function getDocumentStatus(
  id: number,
): Promise<{
  id: number;
  status: string;
  error_message?: string | null;
  classification?: string | null;
  page_count?: number | null;
}> {
  const response = await fetch(`${API_URL}/documents/${id}/status`, {
    headers: authHeaders(),
  });
  if (!response.ok) throw new Error(await parseError(response));
  return response.json();
}

export async function exportReport(options: {
  documentIds: number[];
  mode: DocMode;
  question: string;
  conversationId?: string | null;
  clientId?: number | null;
}): Promise<{ content: string }> {
  const response = await fetch(`${API_URL}/documents/report`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({
      document_ids: options.documentIds,
      mode: options.mode,
      question: options.question,
      conversation_id: options.conversationId || null,
      client_id: options.clientId ?? null,
    }),
  });
  if (!response.ok) throw new Error(await parseError(response));
  return response.json();
}

export async function listClients(): Promise<
  Array<{ id: number; name: string }>
> {
  const response = await fetch(`${API_URL}/clients`, { headers: authHeaders() });
  if (!response.ok) throw new Error(await parseError(response));
  return response.json();
}

export async function createClient(name: string): Promise<{ id: number }> {
  const response = await fetch(`${API_URL}/clients`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ name }),
  });
  if (!response.ok) throw new Error(await parseError(response));
  return response.json();
}
