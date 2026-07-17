import { TopNav } from "@/components/dashboard/top-nav";
import { EmployeeDirectory } from "@/components/dashboard/employee-directory";

export const metadata = { title: "Employees — MeetingMind AI" };

export default function EmployeesPage() {
  return (
    <>
      <TopNav title="Employees" />
      <main className="flex-1 overflow-y-auto p-4 md:p-6">
        <EmployeeDirectory />
      </main>
    </>
  );
}
