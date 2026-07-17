"use client";

import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { workspaceApi } from "@/lib/api";
import { useAuthStore } from "@/store/auth";

interface Workspace {
  id: string;
  name: string;
  slug: string;
  role: string;
}

/**
 * Automatically selects the first available workspace if none is active.
 * Runs silently in the background — no UI rendered.
 * Solves the blank-page issue when navigating directly to /meetings, /employees, etc.
 */
export function useAutoWorkspace() {
  const { activeWorkspaceId, setWorkspace } = useAuthStore();

  const { data } = useQuery<{ data: Workspace[] }>({
    queryKey: ["workspaces"],
    queryFn: () => workspaceApi.list(),
    staleTime: 60_000,
  });

  useEffect(() => {
    if (!activeWorkspaceId && data?.data?.length) {
      setWorkspace(data.data[0].id);
    }
  }, [activeWorkspaceId, data, setWorkspace]);
}
