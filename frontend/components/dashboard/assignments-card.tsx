"use client";

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Send, Mail, Loader2, CheckCircle, XCircle, UserX, UsersRound } from "lucide-react";
import Link from "next/link";
import { meetingApi, workspaceApi, type WorkspaceRole } from "@/lib/api";
import { useAuthStore } from "@/store/auth";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";

interface EmployeeBrief {
  id?: string | null;
  name: string;
  email: string;
  department?: string | null;
}

interface AssignmentItem {
  action_index: number;
  item: string;
  owner?: string | null;
  deadline?: string | null;
  match_status: "matched" | "ambiguous" | "unmatched" | "pending" | "sent" | "failed";
  employee?: EmployeeBrief | null;
  candidates: EmployeeBrief[];
  sent_at?: string | null;
  error?: string | null;
}

interface AssignmentsResponse {
  meeting_id: string;
  email_configured: boolean;
  items: AssignmentItem[];
}

interface Member {
  user_id: string;
  role: WorkspaceRole;
}

interface SendResult {
  queued: number;
  already_sent: number;
  unmatched: number;
  ambiguous: number;
}

function apiError(err: unknown): string | null {
  const e = err as { response?: { data?: { detail?: string } } } | null;
  return e?.response?.data?.detail ?? null;
}

function StatusChip({ a }: { a: AssignmentItem }) {
  switch (a.match_status) {
    case "matched":
      return (
        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700">
          <Mail className="h-3 w-3" /> {a.employee?.name} · {a.employee?.email}
        </span>
      );
    case "pending":
      return (
        <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-700">
          <Loader2 className="h-3 w-3 animate-spin" /> Sending to {a.employee?.email}…
        </span>
      );
    case "sent":
      return (
        <span className="inline-flex items-center gap-1 rounded-full bg-green-50 px-2 py-0.5 text-xs font-medium text-green-700">
          <CheckCircle className="h-3 w-3" /> Sent to {a.employee?.email}
          {a.sent_at && (
            <span className="text-green-500">
              · {new Date(a.sent_at).toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })}
            </span>
          )}
        </span>
      );
    case "failed":
      return (
        <span className="inline-flex items-center gap-1 rounded-full bg-red-50 px-2 py-0.5 text-xs font-medium text-red-700">
          <XCircle className="h-3 w-3" /> Failed{a.error ? `: ${a.error.slice(0, 80)}` : ""}
        </span>
      );
    case "ambiguous":
      return (
        <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-700">
          <UsersRound className="h-3 w-3" /> {a.candidates.length} possible matches
          {a.candidates.length > 0 && ` (${a.candidates.map((c) => c.name).join(", ")})`}
        </span>
      );
    default:
      return (
        <span className="inline-flex items-center gap-1 rounded-full bg-gray-100 px-2 py-0.5 text-xs font-medium text-gray-500">
          <UserX className="h-3 w-3" /> No matching employee
        </span>
      );
  }
}

export function AssignmentsCard({ meetingId }: { meetingId: string }) {
  const qc = useQueryClient();
  const { user, activeWorkspaceId } = useAuthStore();

  const { data } = useQuery<{ data: AssignmentsResponse }>({
    queryKey: ["assignments", meetingId],
    queryFn: () => meetingApi.assignments(activeWorkspaceId!, meetingId),
    enabled: !!activeWorkspaceId,
    // Poll while any email is still queued for the background worker.
    refetchInterval: (query) => {
      const items = (query.state.data as { data: AssignmentsResponse } | undefined)?.data?.items;
      return items?.some((i) => i.match_status === "pending") ? 4000 : false;
    },
  });

  const membersQuery = useQuery<{ data: Member[] }>({
    queryKey: ["members", activeWorkspaceId],
    queryFn: () => workspaceApi.listMembers(activeWorkspaceId!),
    enabled: !!activeWorkspaceId,
  });

  const myRole = (membersQuery.data?.data ?? []).find((m) => m.user_id === user?.id)?.role;
  const canManage = myRole === "owner" || myRole === "admin";

  const send = useMutation({
    mutationFn: () => meetingApi.sendAssignments(activeWorkspaceId!, meetingId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["assignments", meetingId] }),
  });

  if (!data?.data) return null;
  const { email_configured, items } = data.data;
  if (items.length === 0) return null;

  const sendable = items.filter((i) => i.match_status === "matched" || i.match_status === "failed").length;
  const sentCount = items.filter((i) => i.match_status === "sent").length;
  const sendResult = send.data?.data as SendResult | undefined;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-base">
          <Send className="h-4 w-4 text-emerald-500" /> Work Assignments
          {sentCount > 0 && (
            <span className="ml-1 rounded-full bg-green-100 px-2 py-0.5 text-xs font-medium text-green-700">
              {sentCount} sent
            </span>
          )}
        </CardTitle>
        <CardDescription>
          Action items matched to your{" "}
          <Link href="/employees" className="text-emerald-600 underline">employee directory</Link>
          {" "}— review, then email each person their assigned work
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <ul className="divide-y divide-gray-100">
          {items.map((a) => (
            <li key={a.action_index} className="space-y-1.5 py-3 first:pt-0 last:pb-0">
              <p className="text-sm text-gray-800">{a.item}</p>
              <div className="flex flex-wrap items-center gap-2">
                {a.owner && (
                  <span className="text-xs text-gray-400">Owner: {a.owner}</span>
                )}
                <StatusChip a={a} />
              </div>
            </li>
          ))}
        </ul>

        {!email_configured && (
          <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
            Email sending is not configured on the server (set SMTP_USER / SMTP_PASSWORD in the backend .env).
          </div>
        )}

        {apiError(send.error) && <p className="text-sm text-red-600">{apiError(send.error)}</p>}
        {sendResult && (
          <p className="text-sm text-green-700">
            Queued {sendResult.queued} email(s)
            {sendResult.already_sent > 0 && ` · ${sendResult.already_sent} already sent`}
            {sendResult.unmatched > 0 && ` · ${sendResult.unmatched} unmatched`}
            {sendResult.ambiguous > 0 && ` · ${sendResult.ambiguous} ambiguous`}
          </p>
        )}

        {canManage && (
          <Button
            onClick={() => send.mutate()}
            disabled={send.isPending || !email_configured || sendable === 0}
            className="gap-1.5"
          >
            <Send className="h-4 w-4" />
            {send.isPending ? "Queuing…" : "Send assignment emails"}
          </Button>
        )}
      </CardContent>
    </Card>
  );
}
