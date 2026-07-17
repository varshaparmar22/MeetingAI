"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Users, Trash2, UserPlus, Building2 } from "lucide-react";
import { workspaceApi, type WorkspaceRole } from "@/lib/api";
import { useAuthStore } from "@/store/auth";
import { displayName } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";

interface Member {
  user_id: string;
  email: string;
  first_name?: string | null;
  last_name?: string | null;
  role: WorkspaceRole;
  created_at: string;
}

interface Workspace {
  id: string;
  name: string;
  slug: string;
}

const ROLES: WorkspaceRole[] = ["owner", "admin", "member"];

function apiError(err: unknown): string | null {
  const e = err as { response?: { data?: { detail?: string } } } | null;
  return e?.response?.data?.detail ?? null;
}

const renameSchema = z.object({
  name: z.string().min(2, "Name required"),
  slug: z.string().min(2).regex(/^[a-z0-9-]+$/, "Lowercase letters, numbers, hyphens only"),
});
type RenameForm = z.infer<typeof renameSchema>;

const inviteSchema = z.object({
  email: z.string().email("Valid email required"),
  role: z.enum(["owner", "admin", "member"]),
});
type InviteForm = z.infer<typeof inviteSchema>;

export function WorkspaceSettings() {
  const router = useRouter();
  const qc = useQueryClient();
  const { user, activeWorkspaceId, setWorkspace } = useAuthStore();

  const wsQuery = useQuery<{ data: Workspace }>({
    queryKey: ["workspace", activeWorkspaceId],
    queryFn: () => workspaceApi.get(activeWorkspaceId!),
    enabled: !!activeWorkspaceId,
  });

  const membersQuery = useQuery<{ data: Member[] }>({
    queryKey: ["members", activeWorkspaceId],
    queryFn: () => workspaceApi.listMembers(activeWorkspaceId!),
    enabled: !!activeWorkspaceId,
  });

  const members = membersQuery.data?.data ?? [];
  const myRole = members.find((m) => m.user_id === user?.id)?.role;
  const canManage = myRole === "owner" || myRole === "admin";
  const isOwner = myRole === "owner";

  // ── Rename ────────────────────────────────────────────────────────────────
  const renameForm = useForm<RenameForm>({
    resolver: zodResolver(renameSchema),
    values: wsQuery.data?.data
      ? { name: wsQuery.data.data.name, slug: wsQuery.data.data.slug }
      : undefined,
  });

  const rename = useMutation({
    mutationFn: (d: RenameForm) => workspaceApi.update(activeWorkspaceId!, d),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["workspace", activeWorkspaceId] });
      qc.invalidateQueries({ queryKey: ["workspaces"] });
    },
  });

  // ── Invite ────────────────────────────────────────────────────────────────
  const inviteForm = useForm<InviteForm>({
    resolver: zodResolver(inviteSchema),
    defaultValues: { role: "member" },
  });

  const invite = useMutation({
    mutationFn: (d: InviteForm) => workspaceApi.addMember(activeWorkspaceId!, d),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["members", activeWorkspaceId] });
      inviteForm.reset({ email: "", role: "member" });
    },
  });

  // ── Role change / remove ────────────────────────────────────────────────────
  const changeRole = useMutation({
    mutationFn: ({ userId, role }: { userId: string; role: WorkspaceRole }) =>
      workspaceApi.updateMemberRole(activeWorkspaceId!, userId, role),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["members", activeWorkspaceId] }),
  });

  const removeMember = useMutation({
    mutationFn: (userId: string) => workspaceApi.removeMember(activeWorkspaceId!, userId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["members", activeWorkspaceId] }),
  });

  // ── Delete workspace ────────────────────────────────────────────────────────
  const deleteWs = useMutation({
    mutationFn: () => workspaceApi.remove(activeWorkspaceId!),
    onSuccess: () => {
      setWorkspace("");
      qc.invalidateQueries({ queryKey: ["workspaces"] });
      router.push("/dashboard");
    },
  });

  if (!activeWorkspaceId) {
    return (
      <div className="rounded-xl border border-dashed border-gray-300 p-8 text-center text-sm text-gray-500">
        Select or create a workspace first.
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {/* General + Members, side by side on wide screens */}
      <div className="grid items-start gap-5 lg:grid-cols-2">
      {/* General */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Building2 className="h-4 w-4 text-emerald-500" /> General
          </CardTitle>
          <CardDescription>
            {canManage ? "Update your workspace name and slug" : "Workspace details (read-only)"}
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={renameForm.handleSubmit((d) => rename.mutate(d))} className="space-y-3">
            <div className="space-y-1.5">
              <Label>Workspace name</Label>
              <Input disabled={!canManage} {...renameForm.register("name")} />
              {renameForm.formState.errors.name && (
                <p className="text-xs text-red-600">{renameForm.formState.errors.name.message}</p>
              )}
            </div>
            <div className="space-y-1.5">
              <Label>Slug</Label>
              <Input disabled={!canManage} {...renameForm.register("slug")} />
              {renameForm.formState.errors.slug && (
                <p className="text-xs text-red-600">{renameForm.formState.errors.slug.message}</p>
              )}
            </div>
            {apiError(rename.error) && <p className="text-sm text-red-600">{apiError(rename.error)}</p>}
            {rename.isSuccess && <p className="text-sm text-green-600">Saved.</p>}
            {canManage && (
              <Button type="submit" disabled={rename.isPending}>
                {rename.isPending ? "Saving…" : "Save changes"}
              </Button>
            )}
          </form>
        </CardContent>
      </Card>

      {/* Members */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Users className="h-4 w-4 text-emerald-500" /> Members
          </CardTitle>
          <CardDescription>People with access to this workspace</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {/* Add member */}
          {canManage && (
            <form
              onSubmit={inviteForm.handleSubmit((d) => invite.mutate(d))}
              className="flex flex-col gap-2 sm:flex-row sm:items-start"
            >
              <div className="flex-1">
                <Input placeholder="user@company.com" {...inviteForm.register("email")} />
                {inviteForm.formState.errors.email && (
                  <p className="mt-1 text-xs text-red-600">{inviteForm.formState.errors.email.message}</p>
                )}
              </div>
              <select
                {...inviteForm.register("role")}
                className="h-10 rounded-md border border-gray-300 bg-white px-3 text-sm capitalize"
              >
                {ROLES.filter((r) => r !== "owner" || isOwner).map((r) => (
                  <option key={r} value={r}>{r}</option>
                ))}
              </select>
              <Button type="submit" disabled={invite.isPending} className="gap-1.5">
                <UserPlus className="h-4 w-4" />
                {invite.isPending ? "Adding…" : "Add"}
              </Button>
            </form>
          )}
          {apiError(invite.error) && <p className="text-sm text-red-600">{apiError(invite.error)}</p>}

          {/* Member list */}
          {membersQuery.isLoading ? (
            <div className="h-20 animate-pulse rounded-lg bg-gray-100" />
          ) : (
            <div className="divide-y divide-gray-100 rounded-lg border border-gray-200">
              {members.map((m) => {
                const isSelf = m.user_id === user?.id;
                return (
                  <div key={m.user_id} className="flex items-center gap-3 px-3 py-2.5">
                    <div className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-full bg-emerald-100 text-xs font-semibold text-emerald-700">
                      {displayName(m).slice(0, 1).toUpperCase()}
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium text-gray-800">
                        {displayName(m)} {isSelf && <span className="text-xs text-gray-400">(you)</span>}
                      </p>
                      <p className="truncate text-xs text-gray-400">{m.email}</p>
                    </div>
                    {canManage && !isSelf ? (
                      <select
                        value={m.role}
                        onChange={(e) =>
                          changeRole.mutate({ userId: m.user_id, role: e.target.value as WorkspaceRole })
                        }
                        disabled={changeRole.isPending}
                        className="h-8 rounded-md border border-gray-300 bg-white px-2 text-xs capitalize"
                      >
                        {ROLES.filter((r) => r !== "owner" || isOwner).map((r) => (
                          <option key={r} value={r}>{r}</option>
                        ))}
                      </select>
                    ) : (
                      <Badge variant="secondary" className="capitalize">{m.role}</Badge>
                    )}
                    {canManage && !isSelf && (
                      <button
                        onClick={() => {
                          if (window.confirm(`Remove ${displayName(m)} from this workspace?`)) {
                            removeMember.mutate(m.user_id);
                          }
                        }}
                        className="rounded p-1 text-gray-400 hover:text-red-600"
                        aria-label="Remove member"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          )}
          {apiError(changeRole.error) && <p className="text-sm text-red-600">{apiError(changeRole.error)}</p>}
          {apiError(removeMember.error) && <p className="text-sm text-red-600">{apiError(removeMember.error)}</p>}
        </CardContent>
      </Card>
      </div>

      {/* Danger zone */}
      {isOwner && (
        <Card className="border-red-200">
          <CardHeader>
            <CardTitle className="text-base text-red-700">Danger Zone</CardTitle>
            <CardDescription>Permanently delete this workspace and its meetings</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            <Button
              variant="outline"
              className="border-red-300 text-red-700 hover:bg-red-50"
              disabled={deleteWs.isPending}
              onClick={() => {
                if (window.confirm("Delete this workspace? This cannot be undone.")) {
                  deleteWs.mutate();
                }
              }}
            >
              <Trash2 className="mr-2 h-4 w-4" />
              {deleteWs.isPending ? "Deleting…" : "Delete workspace"}
            </Button>
            {apiError(deleteWs.error) && <p className="text-sm text-red-600">{apiError(deleteWs.error)}</p>}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
