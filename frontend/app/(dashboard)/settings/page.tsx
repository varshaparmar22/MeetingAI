"use client";

import { useEffect } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { LogOut } from "lucide-react";
import { TopNav } from "@/components/dashboard/top-nav";
import { authApi } from "@/lib/api";
import { useAuthStore, type User } from "@/store/auth";
import { displayName } from "@/lib/utils";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "?";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

function apiError(err: unknown): string | null {
  const e = err as { response?: { data?: { detail?: string } } } | null;
  return e?.response?.data?.detail ?? null;
}

const profileSchema = z.object({
  first_name: z.string().max(100).optional(),
  last_name: z.string().max(100).optional(),
  email: z.string().email("Valid email required"),
});
type ProfileForm = z.infer<typeof profileSchema>;

const passwordSchema = z
  .object({
    current_password: z.string().min(1, "Current password required"),
    new_password: z.string().min(8, "At least 8 characters"),
    confirm_password: z.string(),
  })
  .refine((d) => d.new_password === d.confirm_password, {
    message: "Passwords do not match",
    path: ["confirm_password"],
  });
type PasswordForm = z.infer<typeof passwordSchema>;

export default function SettingsPage() {
  const router = useRouter();
  const qc = useQueryClient();
  const { user: storedUser, setUser, clearAuth } = useAuthStore();

  const { data } = useQuery<{ data: User }>({
    queryKey: ["me"],
    queryFn: () => authApi.me(),
  });
  const user = data?.data ?? storedUser;
  const name = displayName(user);

  // ── Profile form ────────────────────────────────────────────────────────────
  const profileForm = useForm<ProfileForm>({
    resolver: zodResolver(profileSchema),
    values: user
      ? {
          first_name: user.first_name ?? "",
          last_name: user.last_name ?? "",
          email: user.email ?? "",
        }
      : undefined,
  });

  const profile = useMutation({
    mutationFn: (d: ProfileForm) => authApi.updateProfile(d),
    onSuccess: (res) => {
      setUser(res.data);
      qc.invalidateQueries({ queryKey: ["me"] });
    },
  });

  // ── Password form ─────────────────────────────────────────────────────────────
  const passwordForm = useForm<PasswordForm>({ resolver: zodResolver(passwordSchema) });

  const password = useMutation({
    mutationFn: (d: PasswordForm) =>
      authApi.changePassword({ current_password: d.current_password, new_password: d.new_password }),
    onSuccess: () => passwordForm.reset(),
  });

  const { mutate: logout, isPending: loggingOut } = useMutation({
    mutationFn: () => authApi.logout(),
    onSettled: () => {
      clearAuth();
      qc.clear();
      router.push("/login");
    },
  });

  // Clear the password success note after a few seconds.
  useEffect(() => {
    if (password.isSuccess) {
      const t = setTimeout(() => password.reset(), 4000);
      return () => clearTimeout(t);
    }
  }, [password.isSuccess, password]);

  return (
    <>
      <TopNav title="Settings" />
      <main className="flex-1 overflow-y-auto p-4 md:p-6">
        <div className="mx-auto max-w-2xl space-y-5">
          {/* Account header */}
          <Card>
            <CardHeader>
              <CardTitle>Account</CardTitle>
              <CardDescription>Your profile information</CardDescription>
            </CardHeader>
            <CardContent className="space-y-5">
              <div className="flex items-center gap-4">
                <div className="flex h-14 w-14 flex-shrink-0 items-center justify-center rounded-full bg-emerald-100 text-lg font-semibold text-emerald-700">
                  {initials(name)}
                </div>
                <div className="min-w-0">
                  <p className="truncate font-medium text-gray-900">{name || "—"}</p>
                  <p className="truncate text-sm text-gray-500">{user?.email ?? "—"}</p>
                </div>
                <Badge variant={user?.is_active ? "success" : "destructive"} className="ml-auto">
                  {user?.is_active ? "Active" : "Inactive"}
                </Badge>
              </div>

              {/* Edit profile */}
              <form
                onSubmit={profileForm.handleSubmit((d) => profile.mutate(d))}
                className="space-y-3 border-t border-gray-100 pt-4"
              >
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <Label>First name</Label>
                    <Input {...profileForm.register("first_name")} />
                  </div>
                  <div className="space-y-1.5">
                    <Label>Last name</Label>
                    <Input {...profileForm.register("last_name")} />
                  </div>
                </div>
                <div className="space-y-1.5">
                  <Label>Email</Label>
                  <Input type="email" {...profileForm.register("email")} />
                  {profileForm.formState.errors.email && (
                    <p className="text-xs text-red-600">{profileForm.formState.errors.email.message}</p>
                  )}
                </div>
                {apiError(profile.error) && <p className="text-sm text-red-600">{apiError(profile.error)}</p>}
                {profile.isSuccess && <p className="text-sm text-green-600">Profile updated.</p>}
                <Button type="submit" disabled={profile.isPending}>
                  {profile.isPending ? "Saving…" : "Save profile"}
                </Button>
              </form>
            </CardContent>
          </Card>

          {/* Change password */}
          <Card>
            <CardHeader>
              <CardTitle>Password</CardTitle>
              <CardDescription>Change your password</CardDescription>
            </CardHeader>
            <CardContent>
              <form
                onSubmit={passwordForm.handleSubmit((d) => password.mutate(d))}
                className="space-y-3"
              >
                <div className="space-y-1.5">
                  <Label>Current password</Label>
                  <Input type="password" {...passwordForm.register("current_password")} />
                  {passwordForm.formState.errors.current_password && (
                    <p className="text-xs text-red-600">{passwordForm.formState.errors.current_password.message}</p>
                  )}
                </div>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <Label>New password</Label>
                    <Input type="password" {...passwordForm.register("new_password")} />
                    {passwordForm.formState.errors.new_password && (
                      <p className="text-xs text-red-600">{passwordForm.formState.errors.new_password.message}</p>
                    )}
                  </div>
                  <div className="space-y-1.5">
                    <Label>Confirm new password</Label>
                    <Input type="password" {...passwordForm.register("confirm_password")} />
                    {passwordForm.formState.errors.confirm_password && (
                      <p className="text-xs text-red-600">{passwordForm.formState.errors.confirm_password.message}</p>
                    )}
                  </div>
                </div>
                {apiError(password.error) && <p className="text-sm text-red-600">{apiError(password.error)}</p>}
                {password.isSuccess && <p className="text-sm text-green-600">Password updated.</p>}
                <Button type="submit" disabled={password.isPending}>
                  {password.isPending ? "Updating…" : "Update password"}
                </Button>
              </form>
            </CardContent>
          </Card>

          {/* Plan */}
          <Card>
            <CardHeader>
              <CardTitle>Plan</CardTitle>
              <CardDescription>Current subscription</CardDescription>
            </CardHeader>
            <CardContent className="text-sm">
              <div className="flex items-center justify-between">
                <span className="text-gray-500">Current plan</span>
                <Badge variant="secondary">Free</Badge>
              </div>
              <p className="mt-3 text-xs text-gray-400">
                Billing &amp; plan management is coming in a future update (Sprint 4).
              </p>
            </CardContent>
          </Card>

          {/* Session */}
          <Card>
            <CardHeader>
              <CardTitle>Session</CardTitle>
              <CardDescription>Manage your current session</CardDescription>
            </CardHeader>
            <CardContent>
              <Button
                variant="outline"
                onClick={() => logout()}
                disabled={loggingOut}
                className="gap-2 text-gray-700"
              >
                <LogOut className="h-4 w-4" />
                {loggingOut ? "Signing out…" : "Sign out"}
              </Button>
            </CardContent>
          </Card>
        </div>
      </main>
    </>
  );
}
