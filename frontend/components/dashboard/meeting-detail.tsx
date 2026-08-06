"use client";

import { useState, useMemo } from "react";
import { useRouter } from "next/navigation";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft, FileAudio, Clock, CheckCircle, XCircle, Loader2,
  Trash2, ListTodo, Tags, FileText, Copy, Check, User, CalendarClock,
  ChevronDown, ChevronUp, MessageSquareText,
} from "lucide-react";
import { meetingApi } from "@/lib/api";
import { useAuthStore } from "@/store/auth";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { AssignmentsCard } from "@/components/dashboard/assignments-card";
import { MeetingChat } from "@/components/dashboard/meeting-chat";

// Action items may arrive as plain strings or structured objects from the LLM.
type ActionItem =
  | string
  | { item?: string; task?: string; owner?: string; assignee?: string; deadline?: string; due?: string };

interface Meeting {
  id: string;
  title: string;
  original_filename: string;
  status: string;
  job_id?: string | null;
  transcript?: string | null;
  summary?: string | null;
  action_items?: ActionItem[] | null;
  key_topics?: string[] | null;
  created_at: string;
}

const statusConfig: Record<
  string,
  { label: string; variant: "secondary" | "success" | "destructive" | "warning"; Icon: React.FC<{ className?: string }> }
> = {
  uploaded: { label: "Uploaded", variant: "secondary", Icon: Clock },
  processing: { label: "Processing", variant: "warning", Icon: Loader2 },
  completed: { label: "Completed", variant: "success", Icon: CheckCircle },
  failed: { label: "Failed", variant: "destructive", Icon: XCircle },
};

/** Normalize an action item (string | object) into display fields. */
function normalizeAction(a: ActionItem): { text: string; owner?: string; deadline?: string } {
  if (typeof a === "string") return { text: a };
  return {
    text: a.item ?? a.task ?? "",
    owner: a.owner ?? a.assignee,
    deadline: a.deadline ?? a.due,
  };
}

/** Small copy-to-clipboard button with transient "copied" feedback. */
function CopyButton({ text, label = "Copy" }: { text: string; label?: string }) {
  const [copied, setCopied] = useState(false);
  const onCopy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard unavailable — ignore */
    }
  };
  return (
    <button
      onClick={onCopy}
      className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium text-gray-500 transition-colors hover:bg-gray-100 hover:text-gray-700"
    >
      {copied ? <Check className="h-3.5 w-3.5 text-green-500" /> : <Copy className="h-3.5 w-3.5" />}
      {copied ? "Copied" : label}
    </button>
  );
}

// ---------- Transcript formatting helpers ----------

/** Rotating palette for speaker label badges. */
const speakerColors = [
  { bg: "bg-blue-50", border: "border-blue-200", text: "text-blue-700", dot: "bg-blue-500" },
  { bg: "bg-violet-50", border: "border-violet-200", text: "text-violet-700", dot: "bg-violet-500" },
  { bg: "bg-amber-50", border: "border-amber-200", text: "text-amber-700", dot: "bg-amber-500" },
  { bg: "bg-rose-50", border: "border-rose-200", text: "text-rose-700", dot: "bg-rose-500" },
  { bg: "bg-teal-50", border: "border-teal-200", text: "text-teal-700", dot: "bg-teal-500" },
  { bg: "bg-indigo-50", border: "border-indigo-200", text: "text-indigo-700", dot: "bg-indigo-500" },
];

interface TranscriptBlock {
  speaker: string | null;   // e.g. "Speaker 1" or null for plain text
  text: string;             // the paragraph content (trimmed)
}

/**
 * Parse raw transcript into structured blocks.
 *
 * Handles several common formats:
 *  - Speaker labels on their own line:  "[Speaker 1]:\nHello …"
 *  - Speaker labels inline:             "[Speaker 1]: Hello …"
 *  - Paragraphs separated by blank lines
 *  - Long single-paragraph text (split by sentences for readability)
 */
function parseTranscript(raw: string): TranscriptBlock[] {
  const blocks: TranscriptBlock[] = [];

  // Pattern: "[Speaker N]:" or "Speaker N:" (optionally with brackets)
  const speakerRe = /^\[?([Ss]peaker\s*\d+)\]?\s*[:\-–—]\s*/;

  // First split by double newlines (paragraph breaks)
  const paragraphs = raw.split(/\n\s*\n/).map((p) => p.trim()).filter(Boolean);

  if (paragraphs.length > 1) {
    // Multi-paragraph transcript
    for (const para of paragraphs) {
      const match = para.match(speakerRe);
      if (match) {
        blocks.push({ speaker: match[1], text: para.slice(match[0].length).trim() });
      } else {
        blocks.push({ speaker: null, text: para });
      }
    }
  } else {
    // Single block — try splitting by speaker labels within the text
    const lineSplitRe = /(?:^|\n)\[?([Ss]peaker\s*\d+)\]?\s*[:\-–—]\s*/g;
    let lastIdx = 0;
    let lastSpeaker: string | null = null;
    let foundSpeaker = false;

    let match: RegExpExecArray | null;
    while ((match = lineSplitRe.exec(raw)) !== null) {
      foundSpeaker = true;
      // Push text before this speaker label
      const before = raw.slice(lastIdx, match.index).trim();
      if (before) {
        blocks.push({ speaker: lastSpeaker, text: before });
      }
      lastSpeaker = match[1];
      lastIdx = match.index + match[0].length;
    }

    if (foundSpeaker) {
      // Push remaining text after the last speaker label
      const remaining = raw.slice(lastIdx).trim();
      if (remaining) {
        blocks.push({ speaker: lastSpeaker, text: remaining });
      }
    } else {
      // No speaker labels and no paragraph breaks — split by single newlines
      const lines = raw.split(/\n/).map((l) => l.trim()).filter(Boolean);
      if (lines.length > 1) {
        // Group consecutive lines into paragraphs of ~3-5 sentences
        const LINES_PER_PARA = 4;
        for (let i = 0; i < lines.length; i += LINES_PER_PARA) {
          const chunk = lines.slice(i, i + LINES_PER_PARA).join(" ");
          blocks.push({ speaker: null, text: chunk });
        }
      } else {
        // Truly one giant string — split by sentence boundaries for readability
        const sentences = raw.match(/[^.!?]+[.!?]+(?:\s|$)/g);
        if (sentences && sentences.length > 3) {
          const SENTS_PER_PARA = 3;
          for (let i = 0; i < sentences.length; i += SENTS_PER_PARA) {
            const chunk = sentences.slice(i, i + SENTS_PER_PARA).join("").trim();
            if (chunk) blocks.push({ speaker: null, text: chunk });
          }
        } else {
          blocks.push({ speaker: null, text: raw.trim() });
        }
      }
    }
  }

  return blocks;
}

/** Formatted Transcript component with speaker badges and expand/collapse. */
function FormattedTranscript({ transcript }: { transcript: string }) {
  const [expanded, setExpanded] = useState(false);

  const blocks = useMemo(() => parseTranscript(transcript), [transcript]);

  // Build a speaker → color map
  const speakerColorMap = useMemo(() => {
    const map = new Map<string, (typeof speakerColors)[0]>();
    let colorIdx = 0;
    for (const block of blocks) {
      if (block.speaker && !map.has(block.speaker)) {
        map.set(block.speaker, speakerColors[colorIdx % speakerColors.length]);
        colorIdx++;
      }
    }
    return map;
  }, [blocks]);

  const COLLAPSED_LIMIT = 8;
  const isLong = blocks.length > COLLAPSED_LIMIT;
  const visibleBlocks = expanded || !isLong ? blocks : blocks.slice(0, COLLAPSED_LIMIT);
  const hasSpeakers = speakerColorMap.size > 0;

  return (
    <div className="space-y-0.5">
      <div
        className={`rounded-lg bg-gray-50 px-4 py-3 ${
          !expanded && isLong ? "max-h-[32rem] overflow-hidden relative" : ""
        }`}
      >
        <div className="space-y-4">
          {visibleBlocks.map((block, i) => {
            const color = block.speaker ? speakerColorMap.get(block.speaker) : null;
            return (
              <div key={i} className={hasSpeakers ? "pl-0" : ""}>
                {block.speaker && color && (
                  <div className="mb-1.5 flex items-center gap-2">
                    <span className={`inline-flex h-2 w-2 rounded-full ${color.dot}`} />
                    <span
                      className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-semibold ${color.bg} ${color.border} ${color.text}`}
                    >
                      <MessageSquareText className="h-3 w-3" />
                      {block.speaker}
                    </span>
                  </div>
                )}
                <p
                  className={`text-sm leading-relaxed text-gray-700 ${
                    block.speaker ? "ml-4 border-l-2 border-gray-200 pl-3" : ""
                  }`}
                >
                  {block.text}
                </p>
              </div>
            );
          })}
        </div>

        {/* Fade overlay when collapsed */}
        {!expanded && isLong && (
          <div className="pointer-events-none absolute inset-x-0 bottom-0 h-24 bg-gradient-to-t from-gray-50 to-transparent" />
        )}
      </div>

      {/* Expand / Collapse toggle */}
      {isLong && (
        <button
          onClick={() => setExpanded((prev) => !prev)}
          className="flex w-full items-center justify-center gap-1 rounded-b-lg border border-t-0 border-gray-200 bg-white py-2 text-xs font-medium text-gray-500 transition-colors hover:bg-gray-50 hover:text-emerald-600"
        >
          {expanded ? (
            <>
              <ChevronUp className="h-3.5 w-3.5" /> Show less
            </>
          ) : (
            <>
              <ChevronDown className="h-3.5 w-3.5" /> Show full transcript ({blocks.length} paragraphs)
            </>
          )}
        </button>
      )}
    </div>
  );
}

// ---------- Main component ----------

export function MeetingDetail({ meetingId }: { meetingId: string }) {
  const router = useRouter();
  const qc = useQueryClient();
  const { activeWorkspaceId } = useAuthStore();

  const { data, isLoading, isError } = useQuery<{ data: Meeting }>({
    queryKey: ["meeting", meetingId],
    queryFn: () => meetingApi.get(activeWorkspaceId!, meetingId),
    enabled: !!activeWorkspaceId,
    // Poll every 5s while the meeting is still being processed.
    refetchInterval: (query) => {
      const status = (query.state.data as { data: Meeting } | undefined)?.data?.status?.toLowerCase();
      return status === "processing" || status === "uploaded" ? 5000 : false;
    },
  });

  const { mutate: remove, isPending: isDeleting } = useMutation({
    mutationFn: () => meetingApi.remove(activeWorkspaceId!, meetingId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["meetings", activeWorkspaceId] });
      router.push("/meetings");
    },
  });

  if (!activeWorkspaceId) {
    return (
      <div className="rounded-xl border border-dashed border-gray-300 p-8 text-center text-sm text-gray-500">
        Select a workspace to view this meeting.
      </div>
    );
  }

  if (isLoading) {
    return (
      <div className="space-y-4">
        <div className="h-8 w-1/3 animate-pulse rounded bg-gray-100" />
        <div className="h-40 animate-pulse rounded-xl bg-gray-100" />
        <div className="h-40 animate-pulse rounded-xl bg-gray-100" />
      </div>
    );
  }

  if (isError || !data?.data) {
    return (
      <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
        Meeting not found or failed to load.{" "}
        <button onClick={() => router.push("/meetings")} className="underline">
          Back to meetings
        </button>
      </div>
    );
  }

  const m = data.data;
  const cfg = statusConfig[m.status.toLowerCase()] ?? statusConfig.uploaded;
  const isProcessing = ["processing", "uploaded"].includes(m.status.toLowerCase());
  const actions = (m.action_items ?? []).map(normalizeAction).filter((a) => a.text);
  const wordCount = m.transcript ? m.transcript.trim().split(/\s+/).length : 0;

  const handleDelete = () => {
    if (window.confirm(`Delete "${m.title}"? This also removes the file and cannot be undone.`)) {
      remove();
    }
  };

  return (
    <div className="mx-auto max-w-5xl space-y-5">
      {/* Header */}
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <button
            onClick={() => router.push("/meetings")}
            className="mb-2 flex items-center gap-1 text-sm text-gray-500 hover:text-emerald-600 transition-colors"
          >
            <ArrowLeft className="h-4 w-4" /> Back to meetings
          </button>
          <h2 className="flex items-center gap-2 text-xl font-semibold text-gray-900">
            <FileAudio className="h-5 w-5 flex-shrink-0 text-emerald-400" />
            <span className="truncate">{m.title}</span>
          </h2>
          <p className="mt-1 text-xs text-gray-400">
            {m.original_filename} ·{" "}
            {new Date(m.created_at).toLocaleDateString("en-US", {
              month: "short", day: "numeric", year: "numeric",
            })}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant={cfg.variant} className="gap-1">
            <cfg.Icon className={`h-3 w-3 ${isProcessing ? "animate-spin" : ""}`} />
            {cfg.label}
          </Badge>
          <Button variant="outline" size="sm" onClick={handleDelete} disabled={isDeleting}>
            <Trash2 className="h-4 w-4" />
          </Button>
        </div>
      </div>

      {/* Processing banner */}
      {isProcessing && (
        <div className="flex items-center gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-700">
          <Loader2 className="h-4 w-4 animate-spin" />
          Transcribing &amp; summarizing… this page updates automatically.
        </div>
      )}

      {/* Failed banner */}
      {m.status.toLowerCase() === "failed" && (
        <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          Processing failed. Try deleting and re-uploading the recording.
        </div>
      )}

      {/* Summary — hero callout */}
      {m.summary && (
        <div className="relative overflow-hidden rounded-2xl border border-emerald-100 bg-gradient-to-br from-emerald-50 via-white to-white p-6 shadow-sm">
          <div className="mb-3 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-600/10 text-emerald-600">
                <FileText className="h-4 w-4" />
              </span>
              <h3 className="text-sm font-semibold uppercase tracking-wide text-emerald-700">Summary</h3>
            </div>
            <CopyButton text={m.summary} />
          </div>
          <p className="whitespace-pre-wrap text-[15px] leading-relaxed text-gray-800">{m.summary}</p>
        </div>
      )}

      {/* Quick stats row */}
      {!isProcessing && (m.summary || m.transcript) && (
        <div className="grid grid-cols-3 gap-3">
          <div className="rounded-xl border border-gray-200 bg-white p-3 text-center shadow-sm">
            <p className="text-lg font-semibold text-gray-900">{actions.length}</p>
            <p className="text-xs text-gray-500">Action items</p>
          </div>
          <div className="rounded-xl border border-gray-200 bg-white p-3 text-center shadow-sm">
            <p className="text-lg font-semibold text-gray-900">{m.key_topics?.length ?? 0}</p>
            <p className="text-xs text-gray-500">Topics</p>
          </div>
          <div className="rounded-xl border border-gray-200 bg-white p-3 text-center shadow-sm">
            <p className="text-lg font-semibold text-gray-900">{wordCount.toLocaleString()}</p>
            <p className="text-xs text-gray-500">Words</p>
          </div>
        </div>
      )}

      {/* Action items */}
      {actions.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <ListTodo className="h-4 w-4 text-emerald-500" /> Action Items
              <span className="ml-1 rounded-full bg-gray-100 px-2 py-0.5 text-xs font-medium text-gray-500">
                {actions.length}
              </span>
            </CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="divide-y divide-gray-100">
              {actions.map((a, i) => (
                <li key={i} className="flex items-start gap-3 py-3 first:pt-0 last:pb-0">
                  <span className="mt-0.5 flex h-5 w-5 flex-shrink-0 items-center justify-center rounded-full bg-green-100">
                    <CheckCircle className="h-3.5 w-3.5 text-green-600" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="text-sm text-gray-800">{a.text}</p>
                    {(a.owner || a.deadline) && (
                      <div className="mt-1.5 flex flex-wrap items-center gap-2">
                        {a.owner && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700">
                            <User className="h-3 w-3" /> {a.owner}
                          </span>
                        )}
                        {a.deadline && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-700">
                            <CalendarClock className="h-3 w-3" /> {a.deadline}
                          </span>
                        )}
                      </div>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}

      {/* Work assignments — match action items to employees & send emails */}
      {m.status.toLowerCase() === "completed" && actions.length > 0 && (
        <AssignmentsCard meetingId={m.id} />
      )}

      {/* Key topics */}
      {m.key_topics && m.key_topics.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Tags className="h-4 w-4 text-emerald-500" /> Key Topics
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="flex flex-wrap gap-2">
              {m.key_topics.map((topic, i) => (
                <span
                  key={i}
                  className="inline-flex items-center rounded-full border border-emerald-100 bg-emerald-50 px-3 py-1 text-sm font-medium text-emerald-700"
                >
                  {topic}
                </span>
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      {/* Transcript */}
      {m.transcript && (
        <Card>
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <CardTitle className="flex items-center gap-2 text-base">
              <FileText className="h-4 w-4 text-gray-400" /> Transcript
              <span className="ml-1 text-xs font-normal text-gray-400">
                {wordCount.toLocaleString()} words
              </span>
            </CardTitle>
            <CopyButton text={m.transcript} label="Copy all" />
          </CardHeader>
          <CardContent>
            <FormattedTranscript transcript={m.transcript} />
          </CardContent>
        </Card>
      )}

      {/* Chat with Meeting — RAG-powered Q&A */}
      {m.status.toLowerCase() === "completed" && m.transcript && (
        <MeetingChat meetingId={m.id} hasTranscript={!!m.transcript} />
      )}

      {/* Empty results state (done but nothing produced) */}
      {!isProcessing && !m.summary && !m.transcript && m.status.toLowerCase() !== "failed" && (
        <div className="rounded-xl border border-dashed border-gray-300 p-8 text-center text-sm text-gray-500">
          No transcript or summary available for this meeting yet.
        </div>
      )}
    </div>
  );
}
