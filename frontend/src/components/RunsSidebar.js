import { Plus, Trash2 } from "lucide-react";
import { Button } from "./ui/button";
import { StatusPill, Chip, Overline } from "./StatusPill";
import { hostOf, pathOf, timeAgo } from "../lib/api";

const RunCard = ({ run, active, onSelect, onDelete }) => (
  <div
    data-testid={`run-item-${run.id}`}
    role="button"
    tabIndex={0}
    onClick={() => onSelect(run.id)}
    onKeyDown={(e) => e.key === "Enter" && onSelect(run.id)}
    className={`group relative cursor-pointer border-b border-[#1E2A3A] px-4 py-3 transition-colors duration-150 hover:bg-[#151D2A] ${
      active ? "bg-[#151D2A]" : ""
    }`}
  >
    {active && <span className="absolute left-0 top-0 h-full w-[2px] bg-emerald-500" />}
    <div className="flex items-center justify-between gap-2">
      <span className="truncate font-heading text-sm font-bold text-zinc-100">{hostOf(run.start_url)}</span>
      <StatusPill status={run.status} testId={`run-status-${run.id}`} />
    </div>
    <div className="mt-1 truncate font-mono text-[11px] text-emerald-400/70">{pathOf(run.start_url)}</div>
    <div className="mt-2 flex items-center gap-1.5">
      <Chip>L{run.settings.level}</Chip>
      {run.settings.path_prefix && <Chip>{run.settings.path_prefix}</Chip>}
      {run.settings.render_js && <Chip>JS</Chip>}
      <span className="ml-auto font-mono text-[10px] text-zinc-500">
        {run.eligible}/{run.total} · {timeAgo(run.created_at)}
      </span>
    </div>
    {run.status !== "running" && (
      <button
        data-testid={`delete-run-${run.id}`}
        onClick={(e) => {
          e.stopPropagation();
          onDelete(run.id);
        }}
        className="absolute right-2 bottom-2 hidden rounded-sm p-1 text-zinc-500 transition-colors hover:bg-rose-500/10 hover:text-rose-400 group-hover:block"
        aria-label="Delete run"
      >
        <Trash2 className="h-3.5 w-3.5" />
      </button>
    )}
  </div>
);

export const RunsSidebar = ({ runs, selectedId, onSelect, onNew, onDelete }) => (
  <aside className="flex w-full shrink-0 flex-col border-r border-[#1E2A3A] bg-[#0E141D] lg:w-72 xl:w-80">
    <div className="flex items-center justify-between border-b border-[#1E2A3A] px-4 py-3">
      <Overline>Runs · stored locally</Overline>
      <Button
        data-testid="new-run-button"
        size="sm"
        variant="ghost"
        onClick={onNew}
        className="h-7 gap-1 rounded-sm px-2 font-mono text-[11px] uppercase text-emerald-400 hover:bg-emerald-500/10 hover:text-emerald-300"
      >
        <Plus className="h-3.5 w-3.5" /> New
      </Button>
    </div>
    <div data-testid="runs-list" className="thin-scroll max-h-64 flex-1 overflow-y-auto lg:max-h-none">
      {runs.length === 0 && (
        <div data-testid="runs-empty" className="px-4 py-8 font-mono text-xs text-zinc-500">
          No runs yet. Test access, then start a crawl.
        </div>
      )}
      {runs.map((r) => (
        <RunCard key={r.id} run={r} active={r.id === selectedId} onSelect={onSelect} onDelete={onDelete} />
      ))}
    </div>
  </aside>
);
