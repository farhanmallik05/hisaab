import Link from "next/link";

export default function WorkbenchLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen bg-[#f8f6f1] text-zinc-900">
      <header className="sticky top-0 z-20 border-b border-[var(--border)] bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3 sm:px-6">
          <div className="flex items-center gap-4">
            <Link href="/console" className="flex items-center gap-3">
              <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-amber-900 text-sm font-bold text-amber-50">
                हि
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-base font-semibold tracking-tight text-zinc-900">Hisaab</span>
                  <span className="text-sm font-medium text-amber-800">मुनीम कंसोल</span>
                </div>
                <p className="text-xs text-zinc-500">Arhtiya Mandi Settlement &amp; Dispute Workbench</p>
              </div>
            </Link>
          </div>
          <div className="flex items-center gap-3 text-xs text-zinc-600">
            <Link
              href="/"
              className="rounded-lg border border-zinc-300 bg-zinc-50 px-2.5 py-1 font-medium text-zinc-800 transition hover:bg-zinc-100"
            >
              ← Interactive Demo (/)
            </Link>
            <span className="hidden rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 font-medium text-emerald-800 sm:inline-flex">
              rules-v1 · DFPD RMS 2025-26
            </span>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">{children}</main>
    </div>
  );
}
