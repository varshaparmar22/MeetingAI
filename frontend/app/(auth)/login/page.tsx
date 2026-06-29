import { LoginForm } from "@/components/auth/login-form";

export const metadata = { title: "Sign in — MeetingMind AI" };

export default function LoginPage() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-gray-50 px-4">
      <LoginForm />
    </div>
  );
}
