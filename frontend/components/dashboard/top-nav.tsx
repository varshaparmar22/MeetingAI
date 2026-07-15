"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { LogOut, Menu } from "lucide-react";
import { authApi } from "@/lib/api";
import { useAuthStore } from "@/store/auth";
import { useUiStore } from "@/store/ui";
import { displayName } from "@/lib/utils";
import { Button } from "@/components/ui/button";

function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "?";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

export function TopNav({ title }: { title: string }) {
  const router = useRouter();
  const qc = useQueryClient();
  const { user, clearAuth } = useAuthStore();
  const { openMobileSidebar } = useUiStore();

  const { mutate: logout } = useMutation({
    mutationFn: () => authApi.logout(),
    onSettled: () => {
      clearAuth();
      qc.clear();
      router.push("/login");
    },
  });

  return (
    <header className="z-30 flex h-16 shrink-0 items-center justify-between border-b border-gray-200/70 bg-white/80 px-4 backdrop-blur-xl md:px-6">
      <div className="flex items-center gap-2 min-w-0">
        <button
          onClick={openMobileSidebar}
          className="rounded-lg p-1.5 text-gray-500 transition-colors hover:bg-gray-100 md:hidden"
          aria-label="Open menu"
        >
          <Menu className="h-5 w-5" />
        </button>
        <h1 className="truncate text-base font-semibold tracking-tight text-gray-900 md:text-lg">{title}</h1>
      </div>
      <div className="flex items-center gap-3">
        <div className="hidden items-center gap-2.5 sm:flex">
          <div className="flex h-8 w-8 items-center justify-center rounded-full bg-gradient-to-br from-emerald-400 to-teal-600 text-xs font-semibold text-white shadow-sm shadow-emerald-500/25">
            {initials(displayName(user))}
          </div>
          <span className="text-sm font-medium text-gray-700">{displayName(user)}</span>
        </div>
        <Button variant="ghost" size="sm" onClick={() => logout()} className="gap-1.5 text-gray-600">
          <LogOut className="h-4 w-4" />
          <span className="hidden sm:inline">Sign out</span>
        </Button>
      </div>
    </header>
  );
}
