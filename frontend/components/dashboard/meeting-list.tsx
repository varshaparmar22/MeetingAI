"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { FileAudio, Clock, CheckCircle, XCircle, Loader2, Search } from "lucide-react";
import { meetingApi } from "@/lib/api";
import { useAuthStore } from "@/store/auth";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";

interface Meeting {
  id: string;
  title: string | null;
  status: string | null;
  created_at: string;
  original_filename?: string;
}

const statusConfig: Record<string, { label: string; variant: "default" | "secondary" | "success" | "destructive" | "warning"; Icon: React.FC<{ className?: string }> }> = {
  uploaded: { label: "Uploaded", variant: "secondary", Icon: Clock },
  processing: { label: "Processing", variant: "warning", Icon: Loader2 },
  completed: { label: "Completed", variant: "success", Icon: CheckCircle },
  failed: { label: "Failed", variant: "destructive", Icon: XCircle },
};

const STATUS_FILTERS = ["all", "uploaded", "processing", "completed", "failed"] as const;
type StatusFilter = (typeof STATUS_FILTERS)[number];

export function MeetingList() {
  const router = useRouter();
  const { activeWorkspaceId } = useAuthStore();
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");

  const { data, isLoading, isError } = useQuery<{ data: Meeting[] }>({
    queryKey: ["meetings", activeWorkspaceId],
    queryFn: () => meetingApi.list(activeWorkspaceId!),
    enabled: !!activeWorkspaceId,
    retry: false,
    // Keep refreshing while any meeting is still being processed.
    refetchInterval: (query) => {
      const meetings = (query.state.data as { data: Meeting[] } | undefined)?.data ?? [];
      const anyProcessing = meetings.some((m) =>
        ["processing", "uploaded"].includes((m.status ?? "uploaded").toLowerCase())
      );
      return anyProcessing ? 4000 : false;
    },
    refetchIntervalInBackground: true,
  });

  if (!activeWorkspaceId) {
    return (
      <div className="rounded-xl border border-dashed border-gray-300 p-8 text-center text-sm text-gray-500">
        Select or create a workspace to view meetings.
      </div>
    );
  }

  if (isLoading) {
    return (
      <div className="space-y-3">
        {[...Array(3)].map((_, i) => (
          <div key={i} className="h-16 animate-pulse rounded-xl bg-gray-100" />
        ))}
      </div>
    );
  }

  if (isError) {
    return (
      <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
        Failed to load meetings. Please refresh.
      </div>
    );
  }

  const meetings: Meeting[] = data?.data ?? [];

  if (meetings.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-gray-300 bg-white/60 p-12 text-center">
        <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-emerald-50 ring-1 ring-inset ring-emerald-600/10">
          <FileAudio className="h-7 w-7 text-emerald-500" />
        </div>
        <p className="text-sm font-medium text-gray-700">No meetings yet</p>
        <p className="mt-1 text-xs text-gray-400">Upload your first meeting recording to get started.</p>
      </div>
    );
  }

  const query = search.trim().toLowerCase();
  const filtered = meetings.filter((m) => {
    const matchesSearch =
      !query ||
      (m.title ?? "").toLowerCase().includes(query) ||
      (m.original_filename?.toLowerCase().includes(query) ?? false);
    const matchesStatus =
      statusFilter === "all" ||
      (m.status ?? "uploaded").toLowerCase() === statusFilter;
    return matchesSearch && matchesStatus;
  });

  return (
    <div className="space-y-3">
      {/* Search + status filter */}
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400" />
          <Input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by title or filename…"
            className="pl-9"
          />
        </div>
        <div className="flex gap-1 overflow-x-auto">
          {STATUS_FILTERS.map((s) => (
            <button
              key={s}
              onClick={() => setStatusFilter(s)}
              className={`whitespace-nowrap rounded-full px-3.5 py-1.5 text-xs font-medium capitalize transition-all duration-200 ${
                statusFilter === s
                  ? "bg-gradient-to-b from-emerald-500 to-emerald-600 text-white shadow-sm shadow-emerald-600/25"
                  : "bg-white text-gray-600 ring-1 ring-inset ring-gray-200 hover:bg-gray-50 hover:text-gray-900"
              }`}
            >
              {s}
            </button>
          ))}
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="rounded-xl border border-dashed border-gray-300 p-10 text-center text-sm text-gray-500">
          No meetings match your search.
        </div>
      ) : (
        <div className="overflow-x-auto rounded-2xl border border-gray-200/80 bg-white shadow-[0_1px_2px_rgba(16,24,40,0.04),0_8px_24px_-8px_rgba(16,24,40,0.08)]">
          <table className="w-full min-w-[480px] text-sm">
            <thead className="bg-gray-50/80 text-left text-xs font-medium uppercase tracking-wide text-gray-500">
              <tr>
                <th className="px-4 py-3">Title</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Uploaded</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {filtered.map((m) => {
                const safeStatus = (m.status ?? "uploaded").toLowerCase();
                const cfg = statusConfig[safeStatus] ?? statusConfig.uploaded;
                return (
                  <tr
                    key={m.id}
                    onClick={() => router.push(`/meetings/${m.id}`)}
                    className="cursor-pointer transition-colors hover:bg-emerald-50/40"
                  >
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-3">
                        <div className="flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-lg bg-emerald-50 ring-1 ring-inset ring-emerald-600/10">
                          <FileAudio className="h-4 w-4 text-emerald-600" />
                        </div>
                        <div className="min-w-0">
                          <span className="block max-w-xs truncate font-medium text-gray-800">{m.title ?? m.original_filename ?? "Untitled meeting"}</span>
                          {m.original_filename && <p className="truncate text-xs text-gray-400">{m.original_filename}</p>}
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <Badge variant={cfg.variant} className="gap-1">
                        <cfg.Icon className="h-3 w-3" />
                        {cfg.label}
                      </Badge>
                    </td>
                    <td className="px-4 py-3 text-gray-500">
                      {new Date(m.created_at).toLocaleDateString("en-US", {
                        month: "short", day: "numeric", year: "numeric",
                      })}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
