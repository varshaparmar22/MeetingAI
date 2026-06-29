import { TopNav } from "@/components/dashboard/top-nav";
import { Billing } from "@/components/dashboard/billing";

export const metadata = { title: "Billing — MeetingMind AI" };

export default function BillingPage() {
  return (
    <>
      <TopNav title="Billing" />
      <main className="flex-1 overflow-y-auto p-4 md:p-6">
        <Billing />
      </main>
    </>
  );
}
