import { useRef, useState } from "react";
import { Bot, FileText, Loader2, Plus, RefreshCw, Send, Trash2, Upload, User } from "lucide-react";
import { api, ApiError } from "../api/client";
import type { AssistantDocument, AssistantMessageView, Citation, ConversationView } from "../api/types";
import { useApi } from "../hooks/useApi";
import { Badge, formatTimestamp } from "../components/ui";

const ACCEPTED = ".pdf,.docx,.txt";

const STARTER_PROMPTS = [
  "What maintenance intervals are documented for the Industrial Motor?",
  "Summarize the uploaded maintenance guidelines.",
  "Which procedure applies to a critical vibration anomaly?",
];

export function AssistantPage() {
  const status = useApi(() => api.assistantStatus(), [], 15000);
  const documents = useApi(() => api.assistantDocuments(), [], 15000);
  const conversations = useApi(() => api.conversations(), [], 15000);

  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<AssistantMessageView[]>([]);
  const [question, setQuestion] = useState("");
  const [sending, setSending] = useState(false);
  const [chatError, setChatError] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);

  const geminiReady = status.data?.gemini_configured ?? false;

  const openConversation = async (id: string) => {
    setChatError(null);
    try {
      const detail = await api.conversation(id);
      setConversationId(id);
      setMessages(detail.messages);
    } catch (error) {
      setChatError(error instanceof ApiError ? error.message : String(error));
    }
  };

  const newConversation = () => {
    setConversationId(null);
    setMessages([]);
    setChatError(null);
  };

  const removeConversation = async (id: string) => {
    try {
      await api.deleteConversation(id);
      if (id === conversationId) newConversation();
      conversations.reload();
    } catch (error) {
      setChatError(error instanceof ApiError ? error.message : String(error));
    }
  };

  const send = async (text?: string) => {
    const trimmed = (text ?? question).trim();
    if (!trimmed || sending) return;
    setSending(true);
    setChatError(null);
    const optimistic: AssistantMessageView = {
      id: -Date.now(),
      role: "user",
      content: trimmed,
      citations: null,
      created_at: new Date().toISOString(),
    };
    setMessages((current) => [...current, optimistic]);
    setQuestion("");
    try {
      const response = await api.assistantQuery(trimmed, conversationId);
      setConversationId(response.conversation_id);
      const detail = await api.conversation(response.conversation_id);
      setMessages(detail.messages);
      conversations.reload();
    } catch (error) {
      setMessages((current) => current.filter((message) => message.id !== optimistic.id));
      setQuestion(trimmed);
      setChatError(error instanceof ApiError ? error.message : String(error));
    } finally {
      setSending(false);
    }
  };

  const upload = async (file: File | undefined) => {
    if (!file) return;
    setUploading(true);
    setUploadError(null);
    try {
      await api.uploadAssistantDocument(file);
      documents.reload();
      status.reload();
    } catch (error) {
      setUploadError(error instanceof ApiError ? `${error.status}: ${error.message}` : String(error));
    } finally {
      setUploading(false);
      if (fileInput.current) fileInput.current.value = "";
    }
  };

  const removeDocument = async (document: AssistantDocument) => {
    try {
      await api.deleteAssistantDocument(document.document_id);
      documents.reload();
      status.reload();
    } catch (error) {
      setUploadError(error instanceof ApiError ? error.message : String(error));
    }
  };

  const reindex = async (document: AssistantDocument) => {
    try {
      await api.reindexAssistantDocument(document.document_id);
      documents.reload();
    } catch (error) {
      setUploadError(error instanceof ApiError ? error.message : String(error));
    }
  };

  return (
    <div className="grid gap-4 xl:grid-cols-[13fr_7fr]">
      {/* LEFT (65%): chat */}
      <section className="card-surface flex min-h-[640px] flex-col">
        <header className="flex items-center gap-2 border-b border-white/[0.06] px-4 py-3">
          <Bot className="h-4 w-4 text-info" />
          <h2 className="text-[12px] font-semibold text-text-primary">Maintenance assistant</h2>
          <span className="ml-auto">
            <Badge label={geminiReady ? "AI configured" : "AI not configured"} tone={geminiReady ? "NORMAL" : "WARNING"} />
          </span>
        </header>

        <div className="flex-1 space-y-4 overflow-y-auto p-4">
          {messages.length === 0 && (
            <div className="space-y-3">
              <p className="text-[12px] leading-relaxed text-text-secondary">
                Upload maintenance documents on the right, then ask a question. Every factual answer cites the
                retrieved document, page and excerpt - and the assistant admits when the documents do not contain
                the answer.
              </p>
              <div className="flex flex-wrap gap-1.5">
                {STARTER_PROMPTS.map((prompt) => (
                  <button
                    key={prompt}
                    onClick={() => void send(prompt)}
                    className="rounded-full border border-white/10 px-2.5 py-1 text-[11px] text-text-secondary hover:border-info/40 hover:text-info"
                  >
                    {prompt}
                  </button>
                ))}
              </div>
              {!geminiReady && (
                <p className="rounded-md border border-warn/25 bg-warn/[0.05] px-2.5 py-1.5 text-[10px] text-warn">
                  Gemini is not configured: retrieval and citations work, but natural-language answers are
                  unavailable until GEMINI_API_KEY is set on the backend.
                </p>
              )}
            </div>
          )}
          {messages.map((message) => (
            <MessageBubble key={message.id} message={message} />
          ))}
          {sending && (
            <div className="flex items-center gap-2 text-[11px] text-text-muted">
              <Loader2 className="h-3.5 w-3.5 animate-spin" /> Retrieving evidence and generating an answer…
            </div>
          )}
        </div>

        {chatError && (
          <p className="mx-4 rounded-md border border-crit/30 bg-crit/[0.04] px-2.5 py-1.5 text-[10px] text-crit">{chatError}</p>
        )}
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void send();
          }}
          className="flex items-center gap-2 border-t border-white/[0.06] p-3"
        >
          <input
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            placeholder="Ask about maintenance procedures, intervals, specifications…"
            className="flex-1 rounded-md border border-white/10 bg-elevated px-2.5 py-1.5 text-[12px] text-text-primary placeholder:text-text-faint focus:border-info focus:outline-none"
          />
          <button type="submit" disabled={sending || !question.trim()} title="Send" className="rounded-md bg-telemetry p-1.5 text-white hover:bg-telemetry/80 disabled:opacity-40">
            <Send className="h-3.5 w-3.5" />
          </button>
        </form>
      </section>

      {/* RIGHT (35%): knowledge base */}
      <div className="space-y-4">
        <section className="card-surface">
          <header className="flex items-center gap-2 border-b border-white/[0.06] px-4 py-3">
            <FileText className="h-3.5 w-3.5 text-text-muted" />
            <h2 className="text-[12px] font-semibold text-text-primary">Knowledge base</h2>
            <span className="ml-auto font-mono text-[10px] tabular-nums text-text-muted">
              {status.data?.ready_documents ?? 0} ready · {status.data?.indexed_chunks ?? 0} chunks
            </span>
          </header>
          <div className="p-4">
            <label className="flex cursor-pointer items-center justify-center gap-2 rounded-lg border border-dashed border-white/15 px-3 py-5 text-[11px] text-text-secondary hover:border-info/50 hover:text-info">
              {uploading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Upload className="h-4 w-4" />}
              {uploading ? "Uploading and indexing…" : "Upload PDF, DOCX or TXT"}
              <input ref={fileInput} type="file" accept={ACCEPTED} className="hidden" disabled={uploading} onChange={(event) => void upload(event.target.files?.[0])} />
            </label>
            {uploadError && <p className="mt-2 text-[10px] text-crit">{uploadError}</p>}
            <ul className="mt-3 space-y-1.5">
              {(documents.data ?? []).map((document) => (
                <li key={document.document_id} className="rounded-md border border-white/[0.07] px-2.5 py-2 text-[11px]">
                  <div className="flex items-center gap-1.5">
                    <FileText className="h-3 w-3 shrink-0 text-text-muted" />
                    <span className="truncate text-text-primary" title={document.original_filename}>{document.original_filename}</span>
                    <Badge label={document.status} tone={document.status} />
                  </div>
                  <p className="mt-0.5 font-mono text-[9px] tabular-nums text-text-muted">
                    {document.file_type.toUpperCase()} · {document.chunk_count} chunks · {formatTimestamp(document.uploaded_at)}
                  </p>
                  {document.error_message && <p className="mt-0.5 text-[9px] text-crit">{document.error_message}</p>}
                  <div className="mt-1 flex gap-2">
                    <button onClick={() => void reindex(document)} className="text-[9px] text-info hover:underline">Re-index</button>
                    <button onClick={() => void removeDocument(document)} className="text-[9px] text-crit hover:underline">Delete</button>
                  </div>
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section className="card-surface">
          <header className="flex items-center gap-2 border-b border-white/[0.06] px-4 py-3">
            <RefreshCw className="h-3 w-3 text-text-muted" />
            <h2 className="text-[12px] font-semibold text-text-primary">Conversations</h2>
            <button onClick={newConversation} title="New conversation" className="ml-auto text-info hover:text-info/70">
              <Plus className="h-3.5 w-3.5" />
            </button>
          </header>
          <div className="max-h-56 overflow-y-auto p-2">
            {(conversations.data ?? []).length === 0 ? (
              <p className="px-2 py-3 text-[10px] text-text-muted">No conversations yet - ask a question to start one.</p>
            ) : (
              <ul className="space-y-0.5">
                {conversations.data?.map((conversation: ConversationView) => (
                  <li key={conversation.conversation_id} className="group flex items-center gap-1">
                    <button
                      onClick={() => void openConversation(conversation.conversation_id)}
                      className={`flex-1 truncate rounded px-2 py-1 text-left text-[11px] ${
                        conversation.conversation_id === conversationId ? "bg-info/10 text-info" : "text-text-secondary hover:bg-elevated"
                      }`}
                    >
                      {conversation.title}
                    </button>
                    <button onClick={() => void removeConversation(conversation.conversation_id)} title="Delete conversation" className="text-text-faint opacity-0 hover:text-crit group-hover:opacity-100">
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>

        <section className="card-surface px-4 py-3">
          <h2 className="mb-2 text-[12px] font-semibold text-text-primary">System status</h2>
          <dl className="space-y-1 text-[10px]">
            <StatusLine label="Gemini (answers)" ok={status.data?.gemini_configured ?? false} />
            <StatusLine label={`Embeddings (${status.data?.embedding_model ?? "…"})`} ok={status.data?.embedding_loaded ?? null} />
            <StatusLine label="Vector index" ok={status.data?.vector_chunks !== null && status.data?.vector_chunks !== undefined} detail={`${status.data?.vector_chunks ?? "--"} chunks`} />
            <div className="flex justify-between pt-1 text-text-muted">
              <dt>Documents / failed</dt>
              <dd className="font-mono tabular-nums">{status.data?.documents ?? 0} / {status.data?.failed_documents ?? 0}</dd>
            </div>
          </dl>
        </section>
      </div>
    </div>
  );
}

function StatusLine({ label, ok, detail }: { label: string; ok: boolean | null; detail?: string }) {
  return (
    <div className="flex items-center justify-between">
      <dt className="text-text-muted">{label}</dt>
      <dd>
        <Badge label={ok === null ? "Checking" : ok ? "Available" : "Not configured"} tone={ok === null ? "neutral" : ok ? "NORMAL" : "WARNING"} />
        {detail && <span className="ml-1 text-[9px] text-text-muted">{detail}</span>}
      </dd>
    </div>
  );
}

function MessageBubble({ message }: { message: AssistantMessageView }) {
  const isUser = message.role === "user";
  return (
    <div className={`flex gap-2 ${isUser ? "justify-end" : "justify-start"}`}>
      {!isUser && (
        <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-elevated">
          <Bot className="h-3 w-3 text-info" />
        </span>
      )}
      <div className={`max-w-[85%] ${isUser ? "order-first" : ""}`}>
        <div
          className={`whitespace-pre-line rounded-lg px-3 py-2 text-[11.5px] leading-relaxed ${
            isUser ? "bg-telemetry/15 text-text-primary" : "border border-white/[0.07] bg-elevated text-text-secondary"
          }`}
        >
          {message.content}
        </div>
        {message.citations && message.citations.length > 0 && (
          <div className="mt-1.5 space-y-1">
            {message.citations.map((citation: Citation) => (
              <details key={citation.chunk_id} className="rounded border border-white/[0.07] bg-surface px-2 py-1 text-[10px] text-text-muted">
                <summary className="cursor-pointer text-text-secondary">
                  [{citation.document_name}
                  {citation.page_number !== null ? ` · p.${citation.page_number}` : ""}
                  {citation.section ? ` · ${citation.section}` : ""}]
                </summary>
                <p className="mt-1 leading-relaxed">{citation.excerpt}</p>
              </details>
            ))}
          </div>
        )}
        <p className="mt-0.5 font-mono text-[9px] tabular-nums text-text-faint">{formatTimestamp(message.created_at)}</p>
      </div>
      {isUser && (
        <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-elevated">
          <User className="h-3 w-3 text-text-secondary" />
        </span>
      )}
    </div>
  );
}
