"use client";

import { useState, useRef, useCallback } from "react";
import Link from "next/link";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Upload, FileAudio, CheckCircle, X } from "lucide-react";
import { meetingApi } from "@/lib/api";
import { useAuthStore } from "@/store/auth";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";

const ACCEPTED = [".mp3", ".wav", ".m4a", ".mp4"];
const MAX_SIZE = 500 * 1024 * 1024; // 500 MB

const schema = z.object({
  title: z.string().min(1, "Meeting title required"),
});
type FormData = z.infer<typeof schema>;

export function UploadZone() {
  const qc = useQueryClient();
  const { activeWorkspaceId } = useAuthStore();
  const [file, setFile] = useState<File | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [fileError, setFileError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);
  const [progress, setProgress] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  const { register, handleSubmit, reset, formState: { errors } } = useForm<FormData>({
    resolver: zodResolver(schema),
  });

  const validateFile = (f: File) => {
    const ext = "." + f.name.split(".").pop()?.toLowerCase();
    if (!ACCEPTED.includes(ext)) {
      setFileError(`Unsupported format. Accepted: ${ACCEPTED.join(", ")}`);
      return false;
    }
    if (f.size > MAX_SIZE) {
      setFileError("File exceeds 500 MB limit.");
      return false;
    }
    setFileError(null);
    return true;
  };

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setDragOver(false);
    const f = e.dataTransfer.files[0];
    if (f && validateFile(f)) setFile(f);
  }, []);

  const { mutate, isPending, error } = useMutation({
    mutationFn: ({ title }: FormData) => {
      setProgress(0);
      return meetingApi.upload(activeWorkspaceId!, file!, title, setProgress);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["meetings", activeWorkspaceId] });
      setSuccess(true);
      setFile(null);
      setProgress(0);
      reset();
      setTimeout(() => setSuccess(false), 3000);
    },
  });

  if (!activeWorkspaceId) {
    return (
      <div className="rounded-xl border border-dashed border-gray-300 p-8 text-center text-sm text-gray-500">
        Select or create a workspace before uploading.
      </div>
    );
  }

  if (success) {
    return (
      <div className="flex flex-col items-center gap-3 rounded-2xl border border-green-200 bg-green-50 p-10 text-center animate-fade-up">
        <CheckCircle className="h-10 w-10 text-green-500" />
        <p className="font-medium text-green-700">Upload successful!</p>
        <p className="text-sm text-green-600">Your meeting is queued for processing.</p>
        <Button variant="outline" size="sm" onClick={() => setSuccess(false)}>
          Upload another
        </Button>
      </div>
    );
  }

  return (
    <form onSubmit={handleSubmit((d) => mutate(d))} className="space-y-5">
      <div className="space-y-1.5">
        <Label htmlFor="title">Meeting title</Label>
        <Input id="title" placeholder="Q3 Planning Session" {...register("title")} />
        {errors.title && <p className="text-xs text-red-600">{errors.title.message}</p>}
      </div>

      <div
        onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
        onDragLeave={() => setDragOver(false)}
        onDrop={handleDrop}
        onClick={() => inputRef.current?.click()}
        className={cn(
          "cursor-pointer rounded-2xl border-2 border-dashed p-10 text-center transition-all duration-200",
          dragOver
            ? "scale-[1.01] border-emerald-400 bg-emerald-50"
            : file
            ? "border-green-400 bg-green-50"
            : "border-gray-300 bg-white/60 hover:border-emerald-300 hover:bg-emerald-50/40"
        )}
      >
        <input
          ref={inputRef}
          type="file"
          accept={ACCEPTED.join(",")}
          className="hidden"
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f && validateFile(f)) setFile(f);
          }}
        />

        {file ? (
          <div className="flex flex-col items-center gap-2">
            <FileAudio className="h-8 w-8 text-green-500" />
            <p className="font-medium text-green-700 text-sm">{file.name}</p>
            <p className="text-xs text-green-600">{(file.size / (1024 * 1024)).toFixed(1)} MB</p>
            <button
              type="button"
              onClick={(e) => { e.stopPropagation(); setFile(null); }}
              className="mt-1 flex items-center gap-1 text-xs text-gray-500 hover:text-red-600 transition-colors"
            >
              <X className="h-3 w-3" /> Remove
            </button>
          </div>
        ) : (
          <div className="flex flex-col items-center gap-2">
            <div className="mb-1 flex h-12 w-12 items-center justify-center rounded-2xl bg-emerald-50 ring-1 ring-inset ring-emerald-600/10">
              <Upload className="h-6 w-6 text-emerald-500" />
            </div>
            <p className="text-sm font-medium text-gray-700">Drop your recording here</p>
            <p className="text-xs text-gray-400">or click to browse</p>
            <p className="mt-2 text-xs text-gray-400">{ACCEPTED.join(" · ")} · Max 500 MB</p>
          </div>
        )}
      </div>

      {fileError && <p className="text-sm text-red-600">{fileError}</p>}

      {error && (() => {
        const resp = (error as { response?: { status?: number; data?: { detail?: string } } }).response;
        const detail = resp?.data?.detail;
        // 402 = plan limit reached → show an upgrade prompt instead of a generic error.
        if (resp?.status === 402) {
          return (
            <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
              <p className="font-medium">{detail ?? "You've reached your plan limit."}</p>
              <Link href="/billing" className="mt-1 inline-block font-medium text-emerald-700 underline">
                View plans &amp; upgrade →
              </Link>
            </div>
          );
        }
        return (
          <p className="text-sm text-red-600">
            {detail ?? "Upload failed. Please check your connection and try again."}
          </p>
        );
      })()}

      {isPending && (
        <div className="space-y-1.5">
          <div className="h-2 w-full overflow-hidden rounded-full bg-gray-100">
            <div
              className="h-full rounded-full bg-gradient-to-r from-emerald-400 to-teal-500 transition-all duration-200"
              style={{ width: `${progress}%` }}
            />
          </div>
          <p className="text-center text-xs text-gray-400">
            {progress < 100 ? `Uploading… ${progress}%` : "Processing…"}
          </p>
        </div>
      )}

      <Button type="submit" disabled={!file || isPending} className="w-full">
        {isPending ? "Uploading…" : "Upload meeting"}
      </Button>
    </form>
  );
}
