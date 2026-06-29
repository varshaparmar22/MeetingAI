"use client";

import { create } from "zustand";
import { persist } from "zustand/middleware";

export interface User {
  id: string;
  email: string;
  first_name?: string | null;
  last_name?: string | null;
  is_active: boolean;
  created_at?: string;
}

interface AuthState {
  user: User | null;
  accessToken: string | null;
  activeWorkspaceId: string | null;
  setAuth: (user: User, token: string) => void;
  setUser: (user: User) => void;
  setWorkspace: (id: string) => void;
  clearAuth: () => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      user: null,
      accessToken: null,
      activeWorkspaceId: null,
      setAuth: (user, accessToken) => {
        localStorage.setItem("access_token", accessToken);
        set({ user, accessToken });
      },
      setUser: (user) => set({ user }),
      setWorkspace: (id) => set({ activeWorkspaceId: id }),
      clearAuth: () => {
        localStorage.removeItem("access_token");
        set({ user: null, accessToken: null, activeWorkspaceId: null });
      },
    }),
    {
      name: "meetingmind-auth",
      partialize: (s) => ({
        user: s.user,
        accessToken: s.accessToken,
        activeWorkspaceId: s.activeWorkspaceId,
      }),
    }
  )
);
