import { TopNav } from "@/components/dashboard/top-nav";
import { MeetingDetail } from "@/components/dashboard/meeting-detail";

export const metadata = { title: "Meeting — MeetingMind AI" };

export default async function MeetingDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return (
    <>
      <TopNav title="Meeting" />
      <main className="flex-1 overflow-y-auto p-6">
        <MeetingDetail meetingId={id} />
      </main>
    </>
  );
}
