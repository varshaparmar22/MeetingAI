"use client";

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Plus, Building2, ChevronDown } from "lucide-react";
import { workspaceApi } from "@/lib/api";
import { useAuthStore } from "@/store/auth";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";

interface Workspace {
  id: string;
  name: string;
  slug: string;
  role: string;
}

const schema = z.object({
  name: z.string().min(2, "Name required"),
  slug: z
    .string()
    .min(2, "Slug required")
    .regex(/^[a-z0-9-]+$/, "Slug: lowercase letters, numbers, hyphens only"),
});
type FormData = z.infer<typeof schema>;

export function WorkspaceSwitcher() {
  const qc = useQueryClient();
  const { activeWorkspaceId, setWorkspace } = useAuthStore();
  const [showCreate, setShowCreate] = useState(false);

  const { data, isLoading } = useQuery<{ data: Workspace[] }>({
    queryKey: ["workspaces"],
    queryFn: () => workspaceApi.list(),
  });

  const workspaces: Workspace[] = data?.data ?? [];
  const active = workspaces.find((w) => w.id === activeWorkspaceId);

  const { register, handleSubmit, reset, watch, setValue, formState: { errors } } = useForm<FormData>({
    resolver: zodResolver(schema),
  });

  const nameValue = watch("name", "");

  const { mutate: createWs, isPending } = useMutation({
    mutationFn: (d: FormData) => workspaceApi.create(d),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["workspaces"] });
      setWorkspace(res.data.workspace?.id ?? res.data.id);
      setShowCreate(false);
      reset();
    },
  });

  if (isLoading) {
    return <div className="h-32 animate-pulse rounded-xl bg-gray-100" />;
  }

  if (workspaces.length === 0 || showCreate) {
    return (
      <Card>
        <CardHeader>
          <CardTitle className="text-base">
            {workspaces.length === 0 ? "Create your first workspace" : "New workspace"}
          </CardTitle>
        </CardHeader>
        <form
          onSubmit={handleSubmit((d) => createWs(d))}
        >
          <CardContent className="space-y-3">
            <div className="space-y-1.5">
              <Label>Workspace name</Label>
              <Input
                placeholder="Acme Corp"
                {...register("name")}
                onChange={(e) => {
                  setValue("name", e.target.value);
                  setValue("slug", e.target.value.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, ""));
                }}
              />
              {errors.name && <p className="text-xs text-red-600">{errors.name.message}</p>}
            </div>
            <div className="space-y-1.5">
              <Label>Slug</Label>
              <Input placeholder="acme-corp" {...register("slug")} />
              {errors.slug && <p className="text-xs text-red-600">{errors.slug.message}</p>}
            </div>
          </CardContent>
          <CardFooter className="gap-2">
            {workspaces.length > 0 && (
              <Button type="button" variant="outline" onClick={() => setShowCreate(false)}>
                Cancel
              </Button>
            )}
            <Button type="submit" disabled={isPending} className="flex-1">
              {isPending ? "Creating…" : "Create workspace"}
            </Button>
          </CardFooter>
        </form>
      </Card>
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium uppercase tracking-wide text-gray-400">Workspace</span>
        <button onClick={() => setShowCreate(true)} className="rounded p-1 text-gray-400 hover:text-emerald-600 transition-colors">
          <Plus className="h-4 w-4" />
        </button>
      </div>
      <div className="space-y-1">
        {workspaces.map((ws) => (
          <button
            key={ws.id}
            onClick={() => setWorkspace(ws.id)}
            className={`flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-sm transition-colors ${
              ws.id === activeWorkspaceId
                ? "bg-emerald-50 text-emerald-700 font-medium"
                : "text-gray-600 hover:bg-gray-50"
            }`}
          >
            <Building2 className="h-4 w-4 flex-shrink-0" />
            <span className="truncate">{ws.name}</span>
            <span className="ml-auto text-xs opacity-60">{ws.role}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
