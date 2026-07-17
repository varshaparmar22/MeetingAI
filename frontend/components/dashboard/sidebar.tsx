"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { LayoutDashboard, Upload, FileText, Settings, Users, CreditCard, X, AudioLines, Contact } from "lucide-react";
import { cn } from "@/lib/utils";
import { useUiStore } from "@/store/ui";

const links = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/meetings", label: "Meetings", icon: FileText },
  { href: "/upload", label: "Upload", icon: Upload },
  { href: "/workspace", label: "Workspace", icon: Users },
  { href: "/employees", label: "Employees", icon: Contact },
  { href: "/billing", label: "Billing", icon: CreditCard },
  { href: "/settings", label: "Settings", icon: Settings },
];

function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();
  return (
    <>
      <div className="flex h-16 items-center gap-2.5 border-b border-white/10 px-5">
        <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-emerald-400 to-teal-600 shadow-lg shadow-emerald-500/30">
          <AudioLines className="h-5 w-5 text-white" />
        </div>
        <div className="leading-tight">
          <span className="block text-base font-semibold tracking-tight text-white">MeetingMind</span>
          <span className="block text-[10px] font-medium uppercase tracking-widest text-emerald-400/80">AI</span>
        </div>
      </div>

      <nav className="flex-1 space-y-1 p-3">
        <p className="px-3 pb-2 pt-1 text-[11px] font-medium uppercase tracking-widest text-slate-500">Menu</p>
        {links.map(({ href, label, icon: Icon }) => {
          const active = pathname === href;
          return (
            <Link
              key={href}
              href={href}
              onClick={onNavigate}
              className={cn(
                "group relative flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-all duration-200",
                active
                  ? "bg-emerald-500/10 text-emerald-300"
                  : "text-slate-400 hover:bg-white/5 hover:text-white"
              )}
            >
              {active && (
                <span className="absolute left-0 top-1/2 h-5 w-0.5 -translate-y-1/2 rounded-r-full bg-emerald-400" />
              )}
              <Icon
                className={cn(
                  "h-4 w-4 transition-colors",
                  active ? "text-emerald-400" : "text-slate-500 group-hover:text-slate-300"
                )}
              />
              {label}
            </Link>
          );
        })}
      </nav>

      <div className="border-t border-white/10 p-4">
        <p className="text-[11px] leading-relaxed text-slate-500">
          Transcribe, summarize &amp; act on every meeting.
        </p>
      </div>
    </>
  );
}

export function Sidebar() {
  const { mobileSidebarOpen, closeMobileSidebar } = useUiStore();

  return (
    <>
      {/* Desktop: static column */}
      <aside className="hidden h-full w-60 flex-col bg-slate-950 md:flex">
        <SidebarContent />
      </aside>

      {/* Mobile: slide-in drawer + backdrop */}
      {mobileSidebarOpen && (
        <div
          className="fixed inset-0 z-40 bg-slate-950/60 backdrop-blur-sm md:hidden"
          onClick={closeMobileSidebar}
          aria-hidden="true"
        />
      )}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-50 flex w-60 flex-col bg-slate-950 transition-transform duration-200 md:hidden",
          mobileSidebarOpen ? "translate-x-0" : "-translate-x-full"
        )}
      >
        <button
          onClick={closeMobileSidebar}
          className="absolute right-3 top-4 rounded-lg p-1 text-slate-500 transition-colors hover:bg-white/5 hover:text-white"
          aria-label="Close menu"
        >
          <X className="h-5 w-5" />
        </button>
        <SidebarContent onNavigate={closeMobileSidebar} />
      </aside>
    </>
  );
}
