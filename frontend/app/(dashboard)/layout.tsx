"use client";

import { useEffect, useLayoutEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Sidebar } from "@/components/dashboard/sidebar";
import { useAuthStore } from "@/store/auth";
import { useAutoWorkspace } from "@/components/dashboard/use-auto-workspace";

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const { accessToken } = useAuthStore();
  useAutoWorkspace(); // auto-select first workspace if none is active

  // useLayoutEffect is client-only — no hydration mismatch.
  // Runs synchronously before paint so there's no visible flash.
  const [checked, setChecked] = useState(false);
  const [hasToken, setHasToken] = useState(false);

  useLayoutEffect(() => {
    const token = localStorage.getItem("access_token");
    setHasToken(!!token);
    setChecked(true);
    if (!token) {
      router.replace("/login");
    }
  }, []); // runs once on mount

  // React to logout (clearAuth removes token from store + localStorage)
  useEffect(() => {
    if (checked && !accessToken && !localStorage.getItem("access_token")) {
      router.replace("/login");
    }
  }, [checked, accessToken, router]);

  if (!checked || !hasToken) return null;

  return (
    <div className="flex h-screen overflow-hidden">
      <Sidebar />
      <div className="flex flex-1 flex-col overflow-hidden">
        {children}
      </div>
    </div>
  );
}
