"use client";

import { Check, Copy, X } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

export type BadgeVariant = "obsidian" | "gold" | "emerald" | "crimson" | "neutral";

const BADGE_STYLES: Record<BadgeVariant, string> = {
  obsidian: "border-slate-800 bg-[#171D29] text-slate-300",
  gold: "border-amber-500/35 bg-amber-500/10 text-[#EAB308]",
  emerald: "border-emerald-500/35 bg-emerald-500/10 text-[#10B981]",
  crimson: "border-red-500/35 bg-red-500/10 text-[#EF4444]",
  neutral: "border-slate-700 bg-slate-900/70 text-slate-300",
};

export function Badge({
  children,
  variant = "obsidian",
  className = "",
}: {
  children: React.ReactNode;
  variant?: BadgeVariant;
  className?: string;
}) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium tracking-tight ${BADGE_STYLES[variant]} ${className}`}
    >
      {children}
    </span>
  );
}

export function Tabs<T extends string>({
  items,
  value,
  onChange,
  ariaLabel,
  className = "",
}: {
  items: Array<{ id: T; label: string; hint?: string }>;
  value: T;
  onChange: (id: T) => void;
  ariaLabel: string;
  className?: string;
}) {
  return (
    <div
      role="tablist"
      aria-label={ariaLabel}
      className={`inline-flex flex-wrap gap-1 rounded-lg border border-[#1E293B] bg-[#0D111A] p-1 ${className}`}
    >
      {items.map((item) => {
        const active = value === item.id;
        return (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onChange(item.id)}
            className={`cursor-pointer rounded-md px-3 py-1.5 text-xs font-medium transition-colors duration-150 focus-visible:outline-2 focus-visible:outline-[#EAB308] ${
              active
                ? "bg-[#EAB308] text-[#090B10] font-semibold"
                : "text-slate-300 hover:bg-[#171D29] hover:text-white"
            }`}
          >
            <span>{item.label}</span>
            {item.hint && (
              <span
                className={`ml-1.5 font-mono text-[10px] ${
                  active ? "text-[#090B10]/80" : "text-slate-400"
                }`}
              >
                {item.hint}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}

export function JsonDrawer({
  open,
  onClose,
  title,
  data,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  data: unknown;
}) {
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  const jsonStr = JSON.stringify(data, null, 2);

  const handleCopy = useCallback(async () => {
    if (typeof navigator === "undefined" || !navigator.clipboard) return;
    await navigator.clipboard.writeText(jsonStr);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  }, [jsonStr]);

  if (!open) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={title}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-xs"
      onClick={onClose}
    >
      <div
        className="flex max-h-[84vh] w-full max-w-3xl flex-col overflow-hidden rounded-xl border border-[#1E293B] bg-[#0D111A] shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-[#1E293B] px-4 py-3">
          <div className="flex items-center gap-2">
            <span className="h-2 w-2 rounded-full bg-[#EAB308]" />
            <h3 className="font-mono text-xs font-semibold text-slate-100">{title}</h3>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleCopy}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-[#1E293B] bg-[#171D29] px-2.5 py-1 font-mono text-[11px] text-slate-200 transition hover:border-amber-500/40"
            >
              {copied ? <Check className="h-3.5 w-3.5 text-[#10B981]" /> : <Copy className="h-3.5 w-3.5" />}
              {copied ? "Copied" : "Copy JSON"}
            </button>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close JSON inspector"
              className="cursor-pointer rounded-md p-1 text-slate-400 hover:bg-[#171D29] hover:text-white"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>
        <pre className="overflow-auto p-4 font-mono text-[11px] leading-relaxed text-slate-200">
          {jsonStr}
        </pre>
      </div>
    </div>
  );
}

export interface ToastNotice {
  id: number;
  title: string;
  detail: string;
  tone: "emerald" | "gold" | "crimson";
}

export function ToastBanner({
  toast,
  onDismiss,
}: {
  toast: ToastNotice | null;
  onDismiss: () => void;
}) {
  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(onDismiss, 6000);
    return () => clearTimeout(timer);
  }, [toast, onDismiss]);

  if (!toast) return null;

  const toneBorder =
    toast.tone === "emerald"
      ? "border-emerald-500/45 bg-[#0D1917]"
      : toast.tone === "crimson"
      ? "border-red-500/45 bg-[#1B0F13]"
      : "border-amber-500/45 bg-[#19150B]";

  return (
    <div
      role="status"
      aria-live="polite"
      className={`fixed bottom-5 right-5 z-50 max-w-md rounded-xl border p-3.5 shadow-2xl backdrop-blur-md ${toneBorder}`}
    >
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-semibold text-white">{toast.title}</p>
          <p className="mt-1 font-mono text-[11px] leading-relaxed text-slate-300">{toast.detail}</p>
        </div>
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Dismiss notification"
          className="cursor-pointer rounded p-0.5 text-slate-400 hover:text-white"
        >
          <X className="h-3.5 w-3.5" />
        </button>
      </div>
    </div>
  );
}
