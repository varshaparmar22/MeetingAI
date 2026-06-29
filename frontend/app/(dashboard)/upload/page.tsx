import { TopNav } from "@/components/dashboard/top-nav";
import { UploadZone } from "@/components/dashboard/upload-zone";

export const metadata = { title: "Upload Meeting — MeetingMind AI" };

export default function UploadPage() {
  return (
    <>
      <TopNav title="Upload Meeting" />
      <main className="flex-1 overflow-y-auto p-6">
        <div className="mx-auto max-w-xl">
          <div className="mb-5">
            <h2 className="text-lg font-semibold text-gray-900">Upload a Recording</h2>
            <p className="text-sm text-gray-500 mt-0.5">
              Supported formats: MP3, WAV, M4A, MP4 · Max 500 MB
            </p>
          </div>
          <UploadZone />
        </div>
      </main>
    </>
  );
}
