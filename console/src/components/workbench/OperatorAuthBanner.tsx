"use client";

import { Lock, LogOut, ShieldCheck, Unlock } from "lucide-react";
import { useEffect, useState } from "react";
import {
  type OperatorSessionState,
  fetchOperatorSession,
  loginOperator,
  logoutOperator,
} from "@/lib/api";

export function OperatorAuthBanner({
  onAuthChange,
}: {
  onAuthChange?: (session: OperatorSessionState) => void;
}) {
  const [session, setSession] = useState<OperatorSessionState>({
    auth_required: false,
    authenticated: true,
    mode: "open_demo",
  });
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    fetchOperatorSession()
      .then((s) => {
        if (!active) return;
        setSession(s);
        onAuthChange?.(s);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [onAuthChange]);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!password.trim()) return;
    setBusy(true);
    setAuthError(null);
    try {
      const next = await loginOperator(password);
      setSession(next);
      setPassword("");
      onAuthChange?.(next);
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setBusy(false);
    }
  };

  const handleLogout = async () => {
    setBusy(true);
    try {
      await logoutOperator();
      const next: OperatorSessionState = {
        auth_required: true,
        authenticated: false,
        mode: "protected",
      };
      setSession(next);
      onAuthChange?.(next);
    } finally {
      setBusy(false);
    }
  };

  if (!session.auth_required) {
    return (
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-200 bg-amber-50/70 px-3.5 py-2 text-xs text-amber-950">
        <span className="flex items-center gap-1.5 font-medium">
          <Unlock className="h-3.5 w-3.5 text-amber-700" />
          Open Demo Mode (`DEMO_MODE=1` · set <code className="font-mono">MUNIM_CONSOLE_PASSWORD</code> to lock mutations)
        </span>
        <span className="font-mono text-[11px] text-amber-800">BFF Auth Gate Ready</span>
      </div>
    );
  }

  if (session.authenticated) {
    return (
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2 text-xs text-emerald-950">
        <span className="flex items-center gap-1.5 font-medium">
          <ShieldCheck className="h-3.5 w-3.5 text-emerald-700" />
          Signed Munim Operator Session Active
        </span>
        <button
          type="button"
          onClick={handleLogout}
          disabled={busy}
          className="inline-flex items-center gap-1 rounded-md border border-emerald-300 bg-white px-2.5 py-1 text-[11px] font-medium text-emerald-900 hover:bg-emerald-100 disabled:opacity-50"
        >
          <LogOut className="h-3 w-3" />
          Lock Console
        </button>
      </div>
    );
  }

  return (
    <section
      aria-label="Operator authentication required"
      className="rounded-xl border border-rose-300 bg-rose-50 p-4 text-rose-950 shadow-xs"
    >
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="flex items-center gap-1.5 text-sm font-semibold">
            <Lock className="h-4 w-4 text-rose-700" />
            Munim Operator Sign-In Required
          </h2>
          <p className="mt-0.5 text-xs text-rose-900">
            Production guard enabled (`DEMO_MODE=0` or `MUNIM_CONSOLE_PASSWORD` set). Enter operator passcode to approve payouts or view live cases.
          </p>
        </div>
        <form onSubmit={handleLogin} className="flex items-center gap-2">
          <input
            type="password"
            aria-label="Operator passcode"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Operator passcode..."
            className="rounded-lg border border-rose-300 bg-white px-3 py-1.5 text-xs text-zinc-900"
          />
          <button
            type="submit"
            disabled={busy || !password.trim()}
            className="rounded-lg bg-rose-700 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-rose-800 disabled:opacity-50"
          >
            {busy ? "Signing in..." : "Unlock Console"}
          </button>
        </form>
      </div>
      {authError && (
        <p role="alert" className="mt-2 text-xs font-medium text-rose-800">
          {authError}
        </p>
      )}
    </section>
  );
}
