import { RegisterForm } from "@/components/auth/register-form";

export const metadata = { title: "Create account — MeetingMind AI" };

export default function RegisterPage() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-gray-50 px-4">
      <RegisterForm />
    </div>
  );
}
