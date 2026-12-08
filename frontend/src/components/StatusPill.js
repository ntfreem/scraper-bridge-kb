import { cn } from "../lib/utils";

const STYLES = {
  ok: "bg-emerald-500/10 text-emerald-400 border-emerald-500/30",
  completed: "bg-emerald-500/10 text-emerald-400 border-emerald-500/30",
  fetching: "bg-cyan-500/10 text-cyan-400 border-cyan-500/30 animate-pulse",
  running: "bg-cyan-500/10 text-cyan-400 border-cyan-500/30 animate-pulse",
  queued: "bg-zinc-900 text-zinc-400 border-zinc-700",
  skipped: "bg-zinc-800/60 text-zinc-400 border-zinc-700/50",
  duplicate: "bg-amber-500/10 text-amber-300 border-amber-500/30",
  failed: "bg-rose-500/10 text-rose-400 border-rose-500/30",
  cancelled: "bg-zinc-900 text-zinc-500 border-zinc-800",
  interrupted: "bg-amber-500/10 text-amber-300 border-amber-500/30",
  new: "bg-emerald-950/70 text-emerald-300 border-emerald-500/40",
  changed: "bg-amber-950/70 text-amber-300 border-amber-500/40",
  unchanged: "bg-zinc-900/80 text-zinc-400 border-zinc-700/50",
};

export const StatusPill = ({ status, label, className, testId }) => (
  <span
    data-testid={testId}
    className={cn(
      "inline-flex items-center rounded-sm border px-1.5 py-0.5 font-mono text-[10px] uppercase tracking-[0.12em] whitespace-nowrap",
      STYLES[status] || STYLES.queued,
      className
    )}
  >
    {label || status}
  </span>
);

export const Chip = ({ children, className, testId }) => (
  <span
    data-testid={testId}
    className={cn(
      "inline-flex items-center gap-1 rounded-sm border border-[#1E2A3A] bg-[#111720] px-1.5 py-0.5 font-mono text-[10px] uppercase tracking-[0.12em] text-zinc-400",
      className
    )}
  >
    {children}
  </span>
);

export const Overline = ({ children, className, ...rest }) => (
  <div {...rest} className={cn("font-mono text-[10px] uppercase tracking-[0.18em] text-zinc-500", className)}>{children}</div>
);
