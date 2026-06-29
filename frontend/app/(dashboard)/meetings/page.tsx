import { TopNav } from "@/components/dashboard/top-nav";
import { MeetingList } from "@/components/dashboard/meeting-list";

export const metadata = { title: "Meetings — MeetingMind AI" };

export default function MeetingsPage() {
  return (
    <>
      <TopNav title="Meetings" />
      <main className="flex-1 overflow-y-auto p-6">
        <MeetingList />
      </main>
    </>
  );
}
