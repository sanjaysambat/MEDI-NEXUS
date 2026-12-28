import { Logo } from "@/components/brand/logo";
import { SidebarHospitalVisual } from "@/components/layout/sidebar-hospital-visual";

export function DashboardShellSkeleton({ roleLabel = "Portal" }: { roleLabel?: string }) {
  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[268px_1fr] bg-transparent">
      {/* Desktop Sidebar Skeleton */}
      <aside className="sticky top-0 hidden h-screen flex-col border-r border-[#E4D4FF] lg:flex bg-gradient-to-b from-white via-[#FAF7FF] to-[#EDE2FF] text-[#17132B] overflow-hidden">
        <div className="shrink-0 px-4 pt-4 pb-3">
          <div className="flex flex-col">
            <Logo />
            <span className="mt-0.5 pl-9 text-[10.5px] font-medium text-[#5F5282]">
              Integrated Hospital Platform
            </span>
          </div>

          {/* Purple Gradient User Profile Card Placeholder */}
          <div className="mt-3 rounded-2xl bg-gradient-to-br from-[#4B0082] via-[#7000D8] to-[#9400FF] p-3 text-white shadow-[0_10px_24px_rgba(112,0,216,0.22)]">
            <div className="flex items-center gap-3">
              <div className="h-11 w-11 rounded-full bg-white/25 animate-pulse shrink-0" />
              <div className="space-y-1.5 flex-1 min-w-0">
                <div className="h-3.5 w-28 bg-white/30 rounded animate-pulse" />
                <div className="h-2.5 w-20 bg-white/20 rounded animate-pulse" />
                <div className="h-2.5 w-14 bg-white/20 rounded animate-pulse" />
              </div>
            </div>
          </div>
        </div>

        {/* Navigation placeholder items */}
        <div className="min-h-0 flex-1 overflow-y-auto px-3.5 py-2 space-y-2">
          {Array.from({ length: 8 }).map((_, idx) => (
            <div
              key={idx}
              className="flex items-center gap-3 rounded-xl px-3.5 py-2.5 bg-white/80 border border-purple-100 animate-pulse"
            >
              <div className="h-4 w-4 rounded bg-purple-200 shrink-0" />
              <div
                className="h-3 rounded bg-purple-200/80"
                style={{ width: `${55 + (idx % 3) * 16}%` }}
              />
            </div>
          ))}
        </div>

        <SidebarHospitalVisual />
      </aside>

      {/* Main Content Area Skeleton */}
      <div className="min-w-0 flex flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-purple-200/75 bg-white/80 px-4 backdrop-blur-xl sm:px-6 shadow-xs">
          <div className="flex items-center gap-3">
            <div className="h-9 w-9 rounded-xl bg-purple-100 border border-purple-200 animate-pulse lg:hidden" />
            <span className="hidden rounded-full bg-gradient-to-r from-[#58089E] via-[#7000D8] to-[#9400FF] px-3.5 py-1 text-xs font-bold text-white lg:inline-block">
              {roleLabel}
            </span>
          </div>
          <div className="flex items-center gap-3">
            <div className="h-7 w-32 rounded-full bg-purple-100/80 border border-purple-200 hidden sm:block animate-pulse" />
            <div className="h-9 w-9 rounded-xl bg-purple-100/80 border border-purple-200 animate-pulse" />
            <div className="h-8 w-8 rounded-full bg-purple-200 animate-pulse" />
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1440px] flex-1 p-4 sm:p-6 lg:p-8 space-y-6">
          <div className="h-24 rounded-2xl bg-white/80 border border-purple-200/75 animate-pulse" />
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {Array.from({ length: 4 }).map((_, i) => (
              <div
                key={i}
                className="h-28 rounded-2xl border border-purple-200/75 bg-white/80 p-4 animate-pulse"
              >
                <div className="h-3 w-20 bg-purple-200/70 rounded" />
                <div className="mt-4 h-7 w-16 bg-purple-300/60 rounded" />
              </div>
            ))}
          </div>
          <div className="h-64 rounded-2xl bg-white/80 border border-purple-200/75 animate-pulse" />
        </main>
      </div>
    </div>
  );
}
