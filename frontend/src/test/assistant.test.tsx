import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "../api/client";
import type { AssistantDocument, AssistantQueryResponse, AssistantStatus } from "../api/types";
import { AssistantPage } from "../pages/Assistant";

vi.mock("../api/client", () => ({
  ApiError: class ApiError extends Error {
    status: number;
    constructor(status: number, body: { message?: string } | null) {
      super(body?.message ?? `Request failed with status ${status}`);
      this.status = status;
    }
  },
  api: {
    assistantStatus: vi.fn(),
    assistantDocuments: vi.fn(),
    conversations: vi.fn(),
    uploadAssistantDocument: vi.fn(),
    deleteAssistantDocument: vi.fn(),
    reindexAssistantDocument: vi.fn(),
    assistantQuery: vi.fn(),
    conversation: vi.fn(),
    createConversation: vi.fn(),
    deleteConversation: vi.fn(),
  },
}));

const mocked = vi.mocked(api);

const STATUS: AssistantStatus = {
  configured: false,
  gemini_configured: false,
  gemini_model: "gemini-2.0-flash",
  embedding_model: "all-MiniLM-L6-v2",
  embedding_loaded: true,
  documents: 1,
  ready_documents: 1,
  failed_documents: 0,
  indexed_chunks: 3,
  vector_chunks: 3,
};

const DOCUMENT: AssistantDocument = {
  document_id: "doc-1",
  original_filename: "pump_manual.pdf",
  file_type: "pdf",
  status: "READY",
  chunk_count: 3,
  page_count: 2,
  file_size_bytes: 2048,
  embedding_model: "all-MiniLM-L6-v2",
  error_message: null,
  uploaded_at: "2026-12-09T10:00:00Z",
  indexed_at: "2026-12-09T10:00:05Z",
};

const ANSWER: AssistantQueryResponse = {
  conversation_id: "conv-1",
  answer: "Inspect the bearing weekly.",
  grounded: true,
  citations: [
    {
      document_id: "doc-1",
      document_name: "pump_manual.pdf",
      page_number: 4,
      section: null,
      chunk_id: "doc-1:0",
      excerpt: "Inspect the bearing every 7 days.",
    },
  ],
  llm_model: "gemini-2.0-flash",
};

beforeEach(() => {
  vi.clearAllMocks();
  mocked.assistantStatus.mockResolvedValue(STATUS);
  mocked.assistantDocuments.mockResolvedValue([DOCUMENT]);
  mocked.conversations.mockResolvedValue([]);
  mocked.uploadAssistantDocument.mockResolvedValue(DOCUMENT);
  mocked.deleteAssistantDocument.mockResolvedValue(undefined);
  mocked.reindexAssistantDocument.mockResolvedValue(DOCUMENT);
  mocked.assistantQuery.mockResolvedValue(ANSWER);
  mocked.conversation.mockResolvedValue({
    conversation: { conversation_id: "conv-1", title: "Bearing?", created_at: "2026-12-09T10:00:00Z", updated_at: "2026-12-09T10:00:00Z" },
    messages: [
      { id: 1, role: "user", content: "How often for the bearing?", citations: null, created_at: "2026-12-09T10:00:00Z" },
      { id: 2, role: "assistant", content: "Inspect the bearing weekly.", citations: ANSWER.citations, created_at: "2026-12-09T10:00:01Z" },
    ],
  });
});

function renderAssistant() {
  return render(
    <MemoryRouter>
      <AssistantPage />
    </MemoryRouter>,
  );
}

describe("assistant page", () => {
  it("lists uploaded documents with their indexing status", async () => {
    renderAssistant();
    expect(await screen.findByText("pump_manual.pdf")).toBeInTheDocument();
    expect(screen.getByText("READY")).toBeInTheDocument();
    expect(screen.getByText(/PDF · 3 chunks/)).toBeInTheDocument();
  });

  it("uploads a selected file through the API", async () => {
    const user = userEvent.setup();
    renderAssistant();
    const input = document.querySelector('input[type="file"]') as HTMLInputElement;
    const file = new File(["manual content"], "manual.txt", { type: "text/plain" });
    await user.upload(input, file);
    await waitFor(() => expect(mocked.uploadAssistantDocument).toHaveBeenCalledTimes(1));
  });

  it("shows an upload validation error from the backend", async () => {
    mocked.uploadAssistantDocument.mockRejectedValue(
      new ApiError(400, { error: "bad_request", message: "The PDF could not be parsed", request_id: "r1" }),
    );
    const user = userEvent.setup();
    renderAssistant();
    const input = document.querySelector('input[type="file"]') as HTMLInputElement;
    // Accepted extension with invalid content: the backend rejects it.
    await user.upload(input, new File(["not a real pdf"], "broken.pdf", { type: "application/pdf" }));
    expect(await screen.findByText(/The PDF could not be parsed/)).toBeInTheDocument();
  });

  it("sends a question and renders the answer with citations", async () => {
    const user = userEvent.setup();
    renderAssistant();
    await user.type(
      screen.getByPlaceholderText(/Ask about maintenance/),
      "How often for the bearing?",
    );
    await user.click(screen.getByTitle("Send"));
    await waitFor(() => expect(mocked.assistantQuery).toHaveBeenCalledWith("How often for the bearing?", null));
    expect(await screen.findByText("Inspect the bearing weekly.")).toBeInTheDocument();
    expect(screen.getByText(/\[pump_manual\.pdf · p\.4\]/)).toBeInTheDocument();
    expect(screen.getByText("Inspect the bearing every 7 days.")).toBeInTheDocument();
  });

  it("shows an error state when the query fails", async () => {
    mocked.assistantQuery.mockRejectedValue(
      new ApiError(503, { error: "service_unavailable", message: "Gemini is not configured.", request_id: "r2" }),
    );
    const user = userEvent.setup();
    renderAssistant();
    await user.type(screen.getByPlaceholderText(/Ask about maintenance/), "Question?");
    await user.click(screen.getByTitle("Send"));
    expect(await screen.findByText("Gemini is not configured.")).toBeInTheDocument();
  });

  it("labels an unavailable Gemini service honestly", async () => {
    renderAssistant();
    expect(await screen.findByText("AI not configured")).toBeInTheDocument();
    expect(screen.getAllByText("Not configured").length).toBeGreaterThan(0);
  });

  it("shows a loading indicator while waiting for an answer", async () => {
    let resolveQuery: (value: AssistantQueryResponse) => void = () => undefined;
    mocked.assistantQuery.mockReturnValue(new Promise((resolve) => (resolveQuery = resolve)));
    const user = userEvent.setup();
    renderAssistant();
    await user.type(screen.getByPlaceholderText(/Ask about maintenance/), "Question?");
    await user.click(screen.getByTitle("Send"));
    expect(await screen.findByText(/Retrieving evidence/)).toBeInTheDocument();
    resolveQuery(ANSWER);
    await waitFor(() => expect(screen.queryByText(/Retrieving evidence/)).not.toBeInTheDocument());
  });
});
