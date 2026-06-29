import { TopNav } from "@/components/dashboard/top-nav";
import { WorkspaceSwitcher } from "@/components/dashboard/workspace-switcher";
import { MeetingList } from "@/components/dashboard/meeting-list";

export const metadata = { title: "Dashboard — MeetingMind AI" };

export default function DashboardPage() {
  return (
    <>
      <TopNav title="Dashboard" />
      <div className="flex flex-1 flex-col overflow-y-auto md:flex-row md:overflow-hidden">
        <aside className="w-full border-b border-gray-200 bg-white p-4 md:w-72 md:border-b-0 md:border-r md:overflow-y-auto">
          <WorkspaceSwitcher />
        </aside>
        <main className="flex-1 p-4 md:overflow-y-auto md:p-6">
          <div className="mb-5">
            <h2 className="text-lg font-semibold text-gray-900">Recent Meetings</h2>
            <p className="text-sm text-gray-500 mt-0.5">All recordings in this workspace</p>
          </div>
          <MeetingList />
        </main>
      </div>
    </>
  );
}
