import { TopNav } from "@/components/dashboard/top-nav";
import { WorkspaceSettings } from "@/components/dashboard/workspace-settings";

export const metadata = { title: "Workspace — MeetingMind AI" };

export default function WorkspacePage() {
  return (
    <>
      <TopNav title="Workspace" />
      <main className="flex-1 overflow-y-auto p-4 md:p-6">
        <WorkspaceSettings />
      </main>
    </>
  );
}
