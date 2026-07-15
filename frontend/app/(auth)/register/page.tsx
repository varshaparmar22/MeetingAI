import { RegisterForm } from "@/components/auth/register-form";

export const metadata = { title: "Create account — MeetingMind AI" };

export default function RegisterPage() {
  return (
    <div className="relative flex min-h-screen items-center justify-center overflow-hidden bg-slate-950 px-4">
      {/* Backdrop: subtle grid + emerald glow */}
      <div className="pointer-events-none absolute inset-0 bg-[linear-gradient(to_right,rgba(255,255,255,0.035)_1px,transparent_1px),linear-gradient(to_bottom,rgba(255,255,255,0.035)_1px,transparent_1px)] bg-[size:56px_56px]" />
      <div className="pointer-events-none absolute -top-48 left-1/2 h-[28rem] w-[44rem] -translate-x-1/2 rounded-full bg-emerald-500/20 blur-3xl" />
      <div className="pointer-events-none absolute -bottom-56 -right-40 h-96 w-96 rounded-full bg-teal-500/15 blur-3xl" />

      <div className="relative w-full max-w-md animate-fade-up">
        <RegisterForm />
        <p className="mt-6 text-center text-xs text-slate-500">
          AI meeting transcription · summaries · action items
        </p>
      </div>
    </div>
  );
}
