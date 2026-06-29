"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { LogOut, Menu } from "lucide-react";
import { authApi } from "@/lib/api";
import { useAuthStore } from "@/store/auth";
import { useUiStore } from "@/store/ui";
import { displayName } from "@/lib/utils";
import { Button } from "@/components/ui/button";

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
    <header className="flex h-16 items-center justify-between border-b border-gray-200 bg-white px-4 md:px-6">
      <div className="flex items-center gap-2 min-w-0">
        <button
          onClick={openMobileSidebar}
          className="rounded p-1.5 text-gray-500 hover:bg-gray-100 md:hidden"
          aria-label="Open menu"
        >
          <Menu className="h-5 w-5" />
        </button>
        <h1 className="truncate text-base font-semibold text-gray-900 md:text-lg">{title}</h1>
      </div>
      <div className="flex items-center gap-3">
        <span className="hidden text-sm text-gray-600 sm:inline">
          {displayName(user)}
        </span>
        <Button variant="ghost" size="sm" onClick={() => logout()} className="gap-1.5 text-gray-600">
          <LogOut className="h-4 w-4" />
          <span className="hidden sm:inline">Sign out</span>
        </Button>
      </div>
    </header>
  );
}
