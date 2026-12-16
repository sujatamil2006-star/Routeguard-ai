import { Menu, ShieldCheck, Truck, X } from "lucide-react";

export default function DashboardLayout({
  sidebarContent,
  headerSubtitle,
  backendStatus,
  mobileMenuOpen,
  onMobileMenuOpenChange,
  children,
}) {
  const isHealthy = backendStatus?.ok === true;

  return (
    <div className="flex min-h-screen overflow-x-hidden bg-slate-50 text-slate-900">
      {/* Mobile Sidebar Backdrop */}
      {mobileMenuOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-950/60 backdrop-blur-xs lg:hidden"
          onClick={() => onMobileMenuOpenChange(false)}
        />
      )}

      {/* Dark Navy Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-[min(330px,88vw)] shrink-0 flex-col border-r border-slate-800 bg-slate-950 text-slate-100 transition-transform duration-200 lg:static lg:w-[330px] lg:translate-x-0 ${
          mobileMenuOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex items-center justify-between border-b border-slate-800/90 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-sky-500 text-slate-950 shadow-sm">
              <Truck className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-base font-bold tracking-tight text-white">
                RouteGuard AI
              </h1>
              <p className="text-[11px] font-medium text-slate-400">
                Weather-Aware Freight Routing
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={() => onMobileMenuOpenChange(false)}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white lg:hidden"
            aria-label="Close navigation panel"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto px-5 py-5">
          {sidebarContent}
        </div>

        <div className="border-t border-slate-800/90 px-5 py-3 text-[11px] text-slate-400">
          <div className="flex items-center justify-between">
            <span className="inline-flex items-center gap-1.5">
              <span
                className={`h-2 w-2 rounded-full ${
                  isHealthy ? "bg-emerald-400" : "bg-amber-400"
                }`}
              />
              {backendStatus?.label || "Checking backend..."}
            </span>
            <span className="font-mono text-slate-500">v1.0</span>
          </div>
        </div>
      </aside>

      {/* Main Light Dashboard Workspace */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex items-center justify-between gap-3 border-b border-slate-200 bg-white/95 px-4 py-3 backdrop-blur sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => onMobileMenuOpenChange(true)}
              className="shrink-0 rounded-lg border border-slate-200 bg-white p-2 text-slate-700 hover:bg-slate-50 lg:hidden"
              aria-label="Open trip planner sidebar"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="min-w-0">
              <h2 className="truncate text-sm font-bold text-slate-900 sm:text-base">
                {headerSubtitle || "Corridor Weather & Risk Intelligence"}
              </h2>
              <p className="truncate text-xs text-slate-500">
                Evaluate wind, precipitation, load restrictions, and arrival ETAs
                across 3 route alternatives.
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={() => onMobileMenuOpenChange(true)}
            className="shrink-0 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-800 lg:hidden"
          >
            Trip Planner
          </button>

          <div className="hidden items-center gap-2 rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-600 lg:inline-flex">
            <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
            Spotter AI Assessment
          </div>
        </header>

        <main className="min-w-0 flex-1 space-y-5 p-4 sm:p-6">{children}</main>
      </div>
    </div>
  );
}
