"use client";

import { useState, useRef, useEffect, useCallback } from "react";
import {
  Sparkles, Send, Bot, User, ChevronDown, ChevronUp,
  MessageCircleQuestion, Loader2, AlertCircle, FileText,
} from "lucide-react";
import { meetingApi } from "@/lib/api";
import { useAuthStore } from "@/store/auth";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

// ── Types ────────────────────────────────────────────────────────────────────

interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  sources?: Array<{ chunk_index: number; text: string }>;
}

interface MeetingChatProps {
  meetingId: string;
  hasTranscript: boolean;
}

// ── Suggested questions ──────────────────────────────────────────────────────

const SUGGESTED_QUESTIONS = [
  "What were the key decisions made?",
  "Summarize the action items",
  "What topics were discussed?",
  "Who were the main speakers and what did they say?",
  "Were there any disagreements or concerns raised?",
  "What are the next steps?",
];

// ── Typing indicator ─────────────────────────────────────────────────────────

function TypingIndicator() {
  return (
    <div className="flex items-start gap-3">
      <div className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-emerald-500 to-teal-600 shadow-sm">
        <Bot className="h-4 w-4 text-white" />
      </div>
      <div className="rounded-2xl rounded-tl-md border border-gray-100 bg-gray-50 px-4 py-3">
        <div className="flex items-center gap-1.5">
          <span className="h-2 w-2 animate-bounce rounded-full bg-emerald-400" style={{ animationDelay: "0ms" }} />
          <span className="h-2 w-2 animate-bounce rounded-full bg-emerald-400" style={{ animationDelay: "150ms" }} />
          <span className="h-2 w-2 animate-bounce rounded-full bg-emerald-400" style={{ animationDelay: "300ms" }} />
        </div>
      </div>
    </div>
  );
}

// ── Source citation ──────────────────────────────────────────────────────────

function SourceCitations({ sources }: { sources: Array<{ chunk_index: number; text: string }> }) {
  const [expanded, setExpanded] = useState(false);

  if (!sources || sources.length === 0) return null;

  return (
    <div className="mt-2">
      <button
        onClick={() => setExpanded((prev) => !prev)}
        className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-gray-400 transition-colors hover:bg-gray-100 hover:text-gray-600"
      >
        <FileText className="h-3 w-3" />
        {sources.length} source{sources.length > 1 ? "s" : ""}
        {expanded ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />}
      </button>

      {expanded && (
        <div className="mt-2 space-y-2">
          {sources.map((s, i) => (
            <div
              key={i}
              className="rounded-lg border border-gray-100 bg-white/60 p-3 text-xs leading-relaxed text-gray-500"
            >
              <span className="mb-1 inline-block rounded bg-emerald-50 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-600">
                Excerpt {s.chunk_index + 1}
              </span>
              <p className="mt-1 line-clamp-4">{s.text}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ── Chat message bubble ─────────────────────────────────────────────────────

function MessageBubble({ message }: { message: ChatMessage }) {
  const isUser = message.role === "user";

  return (
    <div className={`flex items-start gap-3 ${isUser ? "flex-row-reverse" : ""}`}>
      {/* Avatar */}
      <div
        className={`flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-xl shadow-sm ${
          isUser
            ? "bg-gradient-to-br from-gray-700 to-gray-800"
            : "bg-gradient-to-br from-emerald-500 to-teal-600"
        }`}
      >
        {isUser ? (
          <User className="h-4 w-4 text-white" />
        ) : (
          <Bot className="h-4 w-4 text-white" />
        )}
      </div>

      {/* Bubble */}
      <div className={`max-w-[80%] ${isUser ? "text-right" : ""}`}>
        <div
          className={`inline-block rounded-2xl px-4 py-3 text-sm leading-relaxed ${
            isUser
              ? "rounded-tr-md bg-gradient-to-br from-emerald-500 to-emerald-600 text-white shadow-sm shadow-emerald-500/20"
              : "rounded-tl-md border border-gray-100 bg-gray-50 text-gray-800"
          }`}
        >
          <p className="whitespace-pre-wrap">{message.content}</p>
        </div>
        {!isUser && message.sources && <SourceCitations sources={message.sources} />}
      </div>
    </div>
  );
}

// ── Main component ──────────────────────────────────────────────────────────

export function MeetingChat({ meetingId, hasTranscript }: MeetingChatProps) {
  const { activeWorkspaceId } = useAuthStore();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isCollapsed, setIsCollapsed] = useState(false);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  // Auto-scroll to bottom when new messages arrive
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isLoading]);

  const sendMessage = useCallback(
    async (question: string) => {
      if (!question.trim() || !activeWorkspaceId || isLoading) return;

      setError(null);
      const userMsg: ChatMessage = { role: "user", content: question.trim() };
      setMessages((prev) => [...prev, userMsg]);
      setInput("");
      setIsLoading(true);

      try {
        // Build history from prior messages (excluding the current one)
        const history = messages.map((m) => ({
          role: m.role,
          content: m.content,
        }));

        const { data } = await meetingApi.chat(activeWorkspaceId, meetingId, {
          question: question.trim(),
          history: history.length > 0 ? history : undefined,
        });

        const assistantMsg: ChatMessage = {
          role: "assistant",
          content: data.answer,
          sources: data.sources,
        };
        setMessages((prev) => [...prev, assistantMsg]);
      } catch (err: unknown) {
        const message =
          (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
          "Failed to get a response. Make sure Ollama is running.";
        setError(message);
      } finally {
        setIsLoading(false);
        // Refocus input
        setTimeout(() => inputRef.current?.focus(), 100);
      }
    },
    [activeWorkspaceId, meetingId, messages, isLoading]
  );

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    sendMessage(input);
  };

  if (!hasTranscript) return null;

  const isEmpty = messages.length === 0;

  return (
    <Card className="overflow-hidden border-emerald-100/50">
      {/* Header */}
      <CardHeader className="flex-row items-center justify-between space-y-0 bg-gradient-to-r from-emerald-50/80 via-teal-50/40 to-transparent pb-4">
        <CardTitle className="flex items-center gap-2.5 text-base">
          <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-br from-emerald-500 to-teal-600 shadow-sm">
            <Sparkles className="h-4 w-4 text-white" />
          </span>
          <span>
            Chat with Meeting
            <span className="ml-2 text-xs font-normal text-gray-400">AI-powered Q&A</span>
          </span>
        </CardTitle>
        <button
          onClick={() => setIsCollapsed((p) => !p)}
          className="rounded-lg p-1.5 text-gray-400 transition-colors hover:bg-white/60 hover:text-gray-600"
        >
          {isCollapsed ? <ChevronDown className="h-4 w-4" /> : <ChevronUp className="h-4 w-4" />}
        </button>
      </CardHeader>

      {!isCollapsed && (
        <CardContent className="p-0">
          {/* Messages area */}
          <div className="max-h-[28rem] min-h-[12rem] overflow-y-auto px-5 py-4">
            {isEmpty && !isLoading && (
              <div className="flex flex-col items-center justify-center py-8 text-center">
                <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-emerald-50 to-teal-50 shadow-inner">
                  <MessageCircleQuestion className="h-7 w-7 text-emerald-400" />
                </div>
                <p className="mb-1 text-sm font-medium text-gray-700">Ask anything about this meeting</p>
                <p className="mb-5 max-w-sm text-xs text-gray-400">
                  Get instant answers powered by AI. The assistant uses the meeting transcript to answer your questions accurately.
                </p>

                {/* Suggested questions */}
                <div className="flex flex-wrap justify-center gap-2">
                  {SUGGESTED_QUESTIONS.map((q, i) => (
                    <button
                      key={i}
                      onClick={() => sendMessage(q)}
                      className="rounded-full border border-gray-200 bg-white px-3 py-1.5 text-xs font-medium text-gray-600 shadow-sm transition-all duration-200 hover:border-emerald-200 hover:bg-emerald-50 hover:text-emerald-700 hover:shadow-md"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {/* Messages list */}
            {!isEmpty && (
              <div className="space-y-4">
                {messages.map((msg, i) => (
                  <MessageBubble key={i} message={msg} />
                ))}
                {isLoading && <TypingIndicator />}
              </div>
            )}

            {/* Error */}
            {error && (
              <div className="mt-3 flex items-start gap-2 rounded-lg border border-red-100 bg-red-50 px-3 py-2 text-xs text-red-600">
                <AlertCircle className="mt-0.5 h-3.5 w-3.5 flex-shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>

          {/* Input bar */}
          <form
            onSubmit={handleSubmit}
            className="flex items-center gap-2 border-t border-gray-100 bg-gray-50/50 px-4 py-3"
          >
            <input
              ref={inputRef}
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask a question about this meeting…"
              disabled={isLoading}
              className="flex-1 rounded-xl border border-gray-200 bg-white px-4 py-2.5 text-sm shadow-sm transition-all duration-200 placeholder:text-gray-400 hover:border-gray-300 focus:border-emerald-400 focus:outline-none focus:ring-4 focus:ring-emerald-500/10 disabled:opacity-50"
            />
            <button
              type="submit"
              disabled={!input.trim() || isLoading}
              className="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-emerald-500 to-emerald-600 text-white shadow-sm shadow-emerald-500/20 transition-all duration-200 hover:from-emerald-600 hover:to-emerald-700 hover:shadow-md disabled:opacity-40 disabled:shadow-none"
            >
              {isLoading ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Send className="h-4 w-4" />
              )}
            </button>
          </form>
        </CardContent>
      )}
    </Card>
  );
}
