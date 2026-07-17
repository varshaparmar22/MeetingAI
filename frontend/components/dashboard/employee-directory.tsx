"use client";

import { useRef, useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Contact, Trash2, UserPlus, FileSpreadsheet, Upload } from "lucide-react";
import { employeeApi, workspaceApi, type WorkspaceRole } from "@/lib/api";
import { useAuthStore } from "@/store/auth";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";

interface Employee {
  id: string;
  name: string;
  email: string;
  department?: string | null;
  created_at: string;
}

interface Member {
  user_id: string;
  role: WorkspaceRole;
}

interface Workspace {
  id: string;
  name: string;
  slug: string;
}

interface ImportResult {
  imported: number;
  skipped: number;
  errors: { row: number; error: string }[];
}

const IMPORT_ACCEPTED = [".csv", ".xlsx"];
const IMPORT_MAX_SIZE = 2 * 1024 * 1024; // 2 MB — matches the backend cap

function apiError(err: unknown): string | null {
  const e = err as { response?: { data?: { detail?: string } } } | null;
  return e?.response?.data?.detail ?? null;
}

const employeeSchema = z.object({
  name: z.string().min(1, "Name required"),
  email: z.string().email("Valid email required"),
  department: z.string().optional(),
});
type EmployeeForm = z.infer<typeof employeeSchema>;

export function EmployeeDirectory() {
  const qc = useQueryClient();
  const { user, activeWorkspaceId } = useAuthStore();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [importResult, setImportResult] = useState<ImportResult | null>(null);

  const employeesQuery = useQuery<{ data: Employee[] }>({
    queryKey: ["employees", activeWorkspaceId],
    queryFn: () => employeeApi.list(activeWorkspaceId!),
    enabled: !!activeWorkspaceId,
  });

  const membersQuery = useQuery<{ data: Member[] }>({
    queryKey: ["members", activeWorkspaceId],
    queryFn: () => workspaceApi.listMembers(activeWorkspaceId!),
    enabled: !!activeWorkspaceId,
  });

  const wsQuery = useQuery<{ data: Workspace }>({
    queryKey: ["workspace", activeWorkspaceId],
    queryFn: () => workspaceApi.get(activeWorkspaceId!),
    enabled: !!activeWorkspaceId,
  });
  const workspaceName = wsQuery.data?.data?.name;

  const employees = employeesQuery.data?.data ?? [];
  const myRole = (membersQuery.data?.data ?? []).find((m) => m.user_id === user?.id)?.role;
  const canManage = myRole === "owner" || myRole === "admin";

  // ── Add single employee ─────────────────────────────────────────────────────
  const form = useForm<EmployeeForm>({ resolver: zodResolver(employeeSchema) });

  const addEmployee = useMutation({
    mutationFn: (d: EmployeeForm) =>
      employeeApi.create(activeWorkspaceId!, {
        name: d.name,
        email: d.email,
        department: d.department || undefined,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["employees", activeWorkspaceId] });
      form.reset({ name: "", email: "", department: "" });
    },
  });

  // ── Delete ──────────────────────────────────────────────────────────────────
  const removeEmployee = useMutation({
    mutationFn: (id: string) => employeeApi.remove(activeWorkspaceId!, id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["employees", activeWorkspaceId] }),
  });

  // ── Bulk import ─────────────────────────────────────────────────────────────
  const importFile = useMutation({
    mutationFn: (file: File) => employeeApi.importFile(activeWorkspaceId!, file),
    onSuccess: (res) => {
      setImportResult(res.data as ImportResult);
      qc.invalidateQueries({ queryKey: ["employees", activeWorkspaceId] });
    },
  });

  const handleFile = (f: File) => {
    setImportResult(null);
    const ext = "." + f.name.split(".").pop()?.toLowerCase();
    if (!IMPORT_ACCEPTED.includes(ext)) {
      setFileError(`Unsupported format. Accepted: ${IMPORT_ACCEPTED.join(", ")}`);
      return;
    }
    if (f.size > IMPORT_MAX_SIZE) {
      setFileError("File exceeds the 2 MB limit.");
      return;
    }
    setFileError(null);
    importFile.mutate(f);
  };

  if (!activeWorkspaceId) {
    return (
      <div className="rounded-xl border border-dashed border-gray-300 p-8 text-center text-sm text-gray-500">
        Select or create a workspace first.
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {workspaceName && (
        <p className="text-sm text-gray-500">
          Employee directory for{" "}
          <span className="font-semibold text-gray-800">{workspaceName}</span>
        </p>
      )}

      {/* Add employee + bulk import, side by side on wide screens */}
      {canManage && (
      <div className="grid items-start gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <UserPlus className="h-4 w-4 text-emerald-500" /> Add employee
            </CardTitle>
            <CardDescription>
              Employees can be assigned meeting action items by email — no account needed
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={form.handleSubmit((d) => addEmployee.mutate(d))} className="space-y-3">
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label>Name</Label>
                  <Input placeholder="Jane Smith" {...form.register("name")} />
                  {form.formState.errors.name && (
                    <p className="text-xs text-red-600">{form.formState.errors.name.message}</p>
                  )}
                </div>
                <div className="space-y-1.5">
                  <Label>Email</Label>
                  <Input type="email" placeholder="jane@company.com" {...form.register("email")} />
                  {form.formState.errors.email && (
                    <p className="text-xs text-red-600">{form.formState.errors.email.message}</p>
                  )}
                </div>
              </div>
              <div className="space-y-1.5">
                <Label>Department <span className="text-gray-400">(optional)</span></Label>
                <Input placeholder="Engineering" {...form.register("department")} />
              </div>
              {apiError(addEmployee.error) && (
                <p className="text-sm text-red-600">{apiError(addEmployee.error)}</p>
              )}
              <Button type="submit" disabled={addEmployee.isPending} className="gap-1.5">
                <UserPlus className="h-4 w-4" />
                {addEmployee.isPending ? "Adding…" : "Add employee"}
              </Button>
            </form>
          </CardContent>
        </Card>

        {/* Bulk import */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <FileSpreadsheet className="h-4 w-4 text-emerald-500" /> Bulk import
            </CardTitle>
            <CardDescription>
              Upload a CSV or Excel (.xlsx) file with columns: name, email, department (optional)
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <input
              ref={fileInputRef}
              type="file"
              accept={IMPORT_ACCEPTED.join(",")}
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) handleFile(f);
                e.target.value = "";
              }}
            />
            <Button
              variant="outline"
              onClick={() => fileInputRef.current?.click()}
              disabled={importFile.isPending}
              className="gap-1.5"
            >
              <Upload className="h-4 w-4" />
              {importFile.isPending ? "Importing…" : "Choose file"}
            </Button>
            {fileError && <p className="text-sm text-red-600">{fileError}</p>}
            {apiError(importFile.error) && (
              <p className="text-sm text-red-600">{apiError(importFile.error)}</p>
            )}
            {importResult && (
              <div className="rounded-lg border border-emerald-100 bg-emerald-50 p-3 text-sm text-emerald-800">
                <p>
                  Imported <span className="font-semibold">{importResult.imported}</span>
                  {importResult.skipped > 0 && <> · skipped {importResult.skipped} duplicate(s)</>}
                  {importResult.errors.length > 0 && <> · {importResult.errors.length} error(s)</>}
                </p>
                {importResult.errors.length > 0 && (
                  <ul className="mt-1.5 list-inside list-disc text-xs text-red-700">
                    {importResult.errors.slice(0, 5).map((e, i) => (
                      <li key={i}>Row {e.row}: {e.error}</li>
                    ))}
                    {importResult.errors.length > 5 && (
                      <li>…and {importResult.errors.length - 5} more</li>
                    )}
                  </ul>
                )}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
      )}

      {/* Directory list */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Contact className="h-4 w-4 text-emerald-500" /> Directory
            <span className="ml-1 rounded-full bg-gray-100 px-2 py-0.5 text-xs font-medium text-gray-500">
              {employees.length}
            </span>
          </CardTitle>
          <CardDescription>
            People in {workspaceName ?? "this workspace"} who can receive action-item assignment emails
          </CardDescription>
        </CardHeader>
        <CardContent>
          {employeesQuery.isLoading ? (
            <div className="h-20 animate-pulse rounded-lg bg-gray-100" />
          ) : employees.length === 0 ? (
            <div className="rounded-lg border border-dashed border-gray-300 p-6 text-center text-sm text-gray-500">
              No employees yet.{canManage && " Add one above or import a CSV/Excel file."}
            </div>
          ) : (
            <div className="divide-y divide-gray-100 rounded-lg border border-gray-200">
              {employees.map((emp) => (
                <div key={emp.id} className="flex items-center gap-3 px-3 py-2.5">
                  <div className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-full bg-emerald-100 text-xs font-semibold text-emerald-700">
                    {emp.name.slice(0, 1).toUpperCase()}
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium text-gray-800">{emp.name}</p>
                    <p className="truncate text-xs text-gray-400">{emp.email}</p>
                  </div>
                  {emp.department && (
                    <Badge variant="secondary">{emp.department}</Badge>
                  )}
                  {canManage && (
                    <button
                      onClick={() => {
                        if (window.confirm(`Remove ${emp.name} from the directory?`)) {
                          removeEmployee.mutate(emp.id);
                        }
                      }}
                      className="rounded p-1 text-gray-400 hover:text-red-600"
                      aria-label="Remove employee"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
          {apiError(removeEmployee.error) && (
            <p className="mt-2 text-sm text-red-600">{apiError(removeEmployee.error)}</p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
