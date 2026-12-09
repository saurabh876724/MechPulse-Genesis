import { useRef, useState } from "react";
import { Bot, FileText, Loader2, Plus, RefreshCw, Send, Trash2, Upload, User } from "lucide-react";
import { api, ApiError } from "../api/client";
import type { AssistantDocument, AssistantMessageView, Citation, ConversationView } from "../api/types";
import { useApi } from "../hooks/useApi";
import { Badge, Card, EmptyState, formatTimestamp } from "../components/ui";

const ACCEPTED = ".pdf,.docx,.txt";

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

  const send = async () => {
    const trimmed = question.trim();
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
    <div className="grid gap-4 xl:grid-cols-4">
      <Card title="Conversations" className="xl:col-span-1" action={
        <button onClick={newConversation} title="New conversation" className="text-accent-400 hover:text-accent-500">
          <Plus className="h-4 w-4" />
        </button>
      }>
        {(conversations.data ?? []).length === 0 ? (
          <EmptyState title="No conversations yet" hint="Ask a question to start one." />
        ) : (
          <ul className="space-y-1">
            {conversations.data?.map((conversation: ConversationView) => (
              <li key={conversation.conversation_id} className="group flex items-center gap-1">
                <button
                  onClick={() => openConversation(conversation.conversation_id)}
                  className={`flex-1 truncate rounded-md px-2 py-1.5 text-left text-xs ${
                    conversation.conversation_id === conversationId
                      ? "bg-accent-500/10 text-accent-400"
                      : "text-mist-300 hover:bg-ink-800"
                  }`}
                >
                  {conversation.title}
                </button>
                <button
                  onClick={() => removeConversation(conversation.conversation_id)}
                  title="Delete conversation"
                  className="text-mist-700 opacity-0 hover:text-crit-400 group-hover:opacity-100"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card
        title="Maintenance assistant"
        subtitle={geminiReady ? `Grounded in uploaded documents · ${status.data?.gemini_model}` : "Document retrieval works; answers require a configured Gemini key"}
        className="xl:col-span-2"
        action={<Badge label={geminiReady ? "AI CONFIGURED" : "AI NOT CONFIGURED"} tone={geminiReady ? "NORMAL" : "WARNING"} />}
      >
        <div className="flex h-[520px] flex-col">
          <div className="flex-1 space-y-4 overflow-y-auto pr-1">
            {messages.length === 0 && (
              <div className="rounded-lg border border-dashed border-ink-700 px-4 py-6 text-xs leading-relaxed text-mist-500">
                Upload a maintenance manual, specification, or procedure on the right, then ask a question.
                Every factual answer cites the retrieved document, page, and excerpt - and the assistant
                admits when the documents do not contain the answer.
              </div>
            )}
            {messages.map((message) => (
              <MessageBubble key={message.id} message={message} />
            ))}
            {sending && (
              <div className="flex items-center gap-2 text-xs text-mist-500">
                <Loader2 className="h-3.5 w-3.5 animate-spin" /> Retrieving evidence and generating an answer…
              </div>
            )}
          </div>

          {chatError && (
            <p className="mt-2 rounded-md border border-crit-500/40 bg-crit-500/5 px-3 py-2 text-[11px] text-crit-400">
              {chatError}
            </p>
          )}
          <form
            onSubmit={(event) => {
              event.preventDefault();
              void send();
            }}
            className="mt-3 flex items-center gap-2 border-t border-ink-800 pt-3"
          >
            <input
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              placeholder="Ask about maintenance procedures, intervals, specifications…"
              className="flex-1 rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-mist-100 placeholder:text-mist-700 focus:border-accent-500 focus:outline-none"
            />
            <button
              type="submit"
              disabled={sending || !question.trim()}
              className="rounded-lg bg-accent-600 p-2 text-white hover:bg-accent-500 disabled:opacity-40"
              title="Send"
            >
              <Send className="h-4 w-4" />
            </button>
          </form>
        </div>
      </Card>

      <div className="space-y-4 xl:col-span-1">
        <Card
          title="Documents"
          subtitle={`${status.data?.ready_documents ?? 0} ready · ${status.data?.indexed_chunks ?? 0} chunks`}
        >
          <label className="flex cursor-pointer items-center justify-center gap-2 rounded-lg border border-dashed border-ink-600 px-3 py-4 text-xs text-mist-300 hover:border-accent-500 hover:text-accent-400">
            {uploading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Upload className="h-4 w-4" />}
            {uploading ? "Uploading and indexing…" : "Upload PDF, DOCX or TXT"}
            <input
              ref={fileInput}
              type="file"
              accept={ACCEPTED}
              className="hidden"
              disabled={uploading}
              onChange={(event) => void upload(event.target.files?.[0])}
            />
          </label>
          {uploadError && <p className="mt-2 text-[11px] text-crit-400">{uploadError}</p>}
          <ul className="mt-3 space-y-2">
            {(documents.data ?? []).map((document) => (
              <li key={document.document_id} className="rounded-md border border-ink-800 px-3 py-2 text-xs">
                <div className="flex items-center gap-1.5">
                  <FileText className="h-3.5 w-3.5 shrink-0 text-mist-500" />
                  <span className="truncate text-mist-100" title={document.original_filename}>
                    {document.original_filename}
                  </span>
                  <Badge label={document.status} tone={document.status === "READY" ? "NORMAL" : document.status === "FAILED" ? "CRITICAL" : "WARNING"} />
                </div>
                <p className="mt-1 text-[10px] text-mist-500">
                  {document.file_type.toUpperCase()} · {document.chunk_count} chunks · {formatTimestamp(document.uploaded_at)}
                </p>
                {document.error_message && <p className="mt-1 text-[10px] text-crit-400">{document.error_message}</p>}
                <div className="mt-1 flex gap-2">
                  <button onClick={() => void reindex(document)} className="text-[10px] text-accent-400 hover:underline">
                    Re-index
                  </button>
                  <button onClick={() => void removeDocument(document)} className="text-[10px] text-crit-400 hover:underline">
                    Delete
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </Card>

        <Card title="System status">
          <dl className="space-y-1.5 text-xs">
            <StatusLine label="Gemini (answers)" ok={status.data?.gemini_configured ?? false} />
            <StatusLine label={`Embeddings (${status.data?.embedding_model ?? "…"})`} ok={status.data?.embedding_loaded ?? null} />
            <StatusLine label="Vector index" ok={status.data?.vector_chunks !== null && status.data?.vector_chunks !== undefined} detail={`${status.data?.vector_chunks ?? "—"} chunks`} />
            <div className="flex justify-between pt-1 text-mist-500">
              <dt>Documents / failed</dt>
              <dd className="number-tabular">
                {status.data?.documents ?? 0} / {status.data?.failed_documents ?? 0}
              </dd>
            </div>
          </dl>
          <button
            onClick={() => {
              status.reload();
              documents.reload();
            }}
            className="mt-3 inline-flex items-center gap-1 text-[11px] text-mist-500 hover:text-mist-300"
          >
            <RefreshCw className="h-3 w-3" /> Refresh status
          </button>
        </Card>
      </div>
    </div>
  );
}

function StatusLine({ label, ok, detail }: { label: string; ok: boolean | null; detail?: string }) {
  return (
    <div className="flex items-center justify-between">
      <dt className="text-mist-500">{label}</dt>
      <dd>
        <Badge
          label={ok === null ? "CHECKING" : ok ? "AVAILABLE" : "NOT CONFIGURED"}
          tone={ok === null ? "STOPPED" : ok ? "NORMAL" : "WARNING"}
        />
        {detail && <span className="ml-1 text-[10px] text-mist-500">{detail}</span>}
      </dd>
    </div>
  );
}

function MessageBubble({ message }: { message: AssistantMessageView }) {
  const isUser = message.role === "user";
  return (
    <div className={`flex gap-2 ${isUser ? "justify-end" : "justify-start"}`}>
      {!isUser && (
        <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-ink-800">
          <Bot className="h-3.5 w-3.5 text-accent-400" />
        </span>
      )}
      <div className={`max-w-[85%] ${isUser ? "order-first" : ""}`}>
        <div
          className={`whitespace-pre-line rounded-lg px-3 py-2 text-xs leading-relaxed ${
            isUser ? "bg-accent-600/20 text-mist-100" : "border border-ink-800 bg-ink-850 text-mist-300"
          }`}
        >
          {message.content}
        </div>
        {message.citations && message.citations.length > 0 && (
          <div className="mt-1.5 space-y-1">
            {message.citations.map((citation: Citation) => (
              <details key={citation.chunk_id} className="rounded-md border border-ink-800 bg-ink-900 px-2 py-1 text-[10px] text-mist-500">
                <summary className="cursor-pointer text-mist-300">
                  [{citation.document_name}
                  {citation.page_number !== null ? ` · p.${citation.page_number}` : ""}
                  {citation.section ? ` · ${citation.section}` : ""}]
                </summary>
                <p className="mt-1 leading-relaxed">{citation.excerpt}</p>
              </details>
            ))}
          </div>
        )}
        <p className="mt-0.5 text-[10px] text-mist-700">{formatTimestamp(message.created_at)}</p>
      </div>
      {isUser && (
        <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-ink-800">
          <User className="h-3.5 w-3.5 text-mist-300" />
        </span>
      )}
    </div>
  );
}
