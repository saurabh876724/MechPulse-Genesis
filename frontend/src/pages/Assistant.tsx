import { Bot, Send } from "lucide-react";
import { Card } from "../components/ui";

export function AssistantPage() {
  return (
    <Card title="AI maintenance assistant" subtitle="Document-grounded answers with citations">
      <div className="flex flex-col items-center gap-3 rounded-lg border border-dashed border-ink-700 px-6 py-12 text-center">
        <span className="flex h-12 w-12 items-center justify-center rounded-full bg-ink-800">
          <Bot className="h-6 w-6 text-accent-400" />
        </span>
        <p className="text-sm font-medium text-mist-300">Assistant not configured yet</p>
        <p className="max-w-md text-xs leading-relaxed text-mist-500">
          The retrieval-augmented assistant (document ingestion, embeddings, and the Gemini-backed answer
          provider) arrives in a later task. This page will never answer with canned responses: until the real
          backend exists, it stays empty.
        </p>
        <div className="mt-2 flex w-full max-w-lg items-center gap-2">
          <input
            disabled
            placeholder="Ask about maintenance manuals once the assistant is available…"
            className="flex-1 rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-mist-300 placeholder:text-mist-700 disabled:opacity-60"
          />
          <button
            disabled
            className="rounded-lg bg-accent-600 p-2 text-white disabled:opacity-40"
            title="Disabled until the RAG backend exists"
          >
            <Send className="h-4 w-4" />
          </button>
        </div>
      </div>
    </Card>
  );
}
