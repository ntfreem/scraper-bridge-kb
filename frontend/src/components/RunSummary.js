import { Loader2, Square } from "lucide-react";
import { Button } from "./ui/button";
import { Chip, Overline, StatusPill } from "./StatusPill";
import { hostOf } from "../lib/api";

const Counter = ({ label, value, tone, testId }) => (
  <div className="min-w-[84px] border-l border-[#1E2A3A] pl-3">
    <Overline>{label}</Overline>
    <div data-testid={testId} className={`mt-0.5 font-heading text-xl font-bold ${tone || "text-zinc-100"}`}>{value}</div>
  </div>
);

export const RunSummary = ({ run, onCancel, cancelling }) => {
  const c = run.counts || {};
  const running = run.status === "running";
  const done = (c.ok || 0) + (c.failed || 0) + (c.duplicate || 0) + (c.cancelled || 0);
  const toFetch = done + (c.queued || 0) + (c.fetching || 0);
  const pct = toFetch ? Math.round((done / toFetch) * 100) : 0;
  const s = run.settings;
  return (
    <section data-testid="run-summary" className="rise rounded-md border border-[#1E2A3A] bg-[#111720] p-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <StatusPill status={run.status} testId="run-status" />
            <Chip>L{s.level}</Chip>
            {s.path_prefix && <Chip>path {s.path_prefix}</Chip>}
            <Chip>limit {s.page_limit}</Chip>
            {s.render_js && <Chip>JS on</Chip>}
          </div>
          <h2 className="mt-2 truncate font-heading text-xl font-bold tracking-tight text-zinc-100 sm:text-2xl">{hostOf(run.start_url)}</h2>
          <div className="truncate font-mono text-xs text-emerald-400/80">{run.start_url}</div>
          {run.error && <div className="mt-2 font-mono text-xs text-rose-400">{run.error}</div>}
        </div>
        {running && (
          <Button data-testid="cancel-crawl-button" variant="destructive" size="sm" onClick={onCancel} disabled={cancelling}
            className="h-8 gap-2 rounded-sm font-mono text-[11px] uppercase tracking-wider">
            {cancelling ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Square className="h-3 w-3" />} Cancel crawl
          </Button>
        )}
      </div>
      <div className="mt-5 flex flex-wrap gap-y-3">
        <Counter label="Discovered" value={run.total} testId="count-discovered" />
        <Counter label="Crawled" value={c.ok || 0} tone="text-emerald-400" testId="count-ok" />
        <Counter label="Eligible" value={run.eligible} tone="text-emerald-300" testId="count-eligible" />
        <Counter label="In queue" value={(c.queued || 0) + (c.fetching || 0)} tone="text-cyan-400" testId="count-queued" />
        <Counter label="Skipped / dup" value={(c.skipped || 0) + (c.duplicate || 0)} tone="text-zinc-400" testId="count-skipped" />
        <Counter label="Failed / cancelled" value={(c.failed || 0) + (c.cancelled || 0)} tone="text-rose-400" testId="count-failed" />
      </div>
      {running && (
        <div className="mt-5">
          <div className="relative h-1 overflow-hidden rounded-full bg-[#1E2A3A]">
            <div data-testid="crawl-progress-bar" className="h-full bg-emerald-500 transition-[width] duration-500" style={{ width: `${pct}%` }} />
            <div className="scan-bar absolute inset-y-0 left-0 w-1/4 bg-gradient-to-r from-transparent via-cyan-400/40 to-transparent" />
          </div>
          <div data-testid="in-flight-urls" className="mt-2 space-y-0.5">
            {(run.in_flight || []).slice(0, 3).map((u) => (
              <div key={u} className="flex items-center gap-2 truncate font-mono text-[11px] text-cyan-300/80">
                <Loader2 className="h-3 w-3 shrink-0 animate-spin" /> {u}
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
};
