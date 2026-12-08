import { useMemo, useState } from "react";
import { Download, Eye, Send } from "lucide-react";
import { Button } from "./ui/button";
import { Checkbox } from "./ui/checkbox";
import { Tabs, TabsList, TabsTrigger } from "./ui/tabs";
import { Chip, StatusPill } from "./StatusPill";
import { pathOf } from "../lib/api";

const FILTERS = {
  all: () => true,
  eligible: (p) => p.eligible,
  skipped: (p) => ["skipped", "duplicate"].includes(p.status),
  failed: (p) => ["failed", "cancelled"].includes(p.status),
};

const Row = ({ p, checked, onToggle, onInspect }) => (
  <tr data-testid={`page-row-${p.seq}`} className="border-b border-[#1E2A3A] transition-colors duration-100 hover:bg-[#151D2A]">
    <td className="w-10 px-3 py-2.5">
      <Checkbox data-testid={`page-select-${p.seq}`} checked={checked} disabled={!p.eligible} onCheckedChange={() => onToggle(p.id)}
        className="border-[#2E415B] data-[state=checked]:bg-emerald-500 data-[state=checked]:text-[#0B0F14]" />
    </td>
    <td className="max-w-0 px-3 py-2.5">
      <div className="truncate font-mono text-xs text-emerald-400/90" title={p.url}>{pathOf(p.url)}</div>
      {p.title && <div className="truncate text-xs text-zinc-400">{p.title}</div>}
    </td>
    <td className="px-3 py-2.5"><Chip testId={`page-level-${p.seq}`}>L{p.depth + 1}</Chip></td>
    <td className="px-3 py-2.5">
      <div className="flex items-center gap-1.5">
        <StatusPill status={p.status} testId={`page-status-${p.seq}`} />
        {p.http_status && <span className="font-mono text-[10px] text-zinc-500">{p.http_status}</span>}
      </div>
    </td>
    <td className="px-3 py-2.5 text-right font-mono text-[11px] text-zinc-400">{p.text_chars ? p.text_chars.toLocaleString() : "—"}</td>
    <td className="max-w-0 px-3 py-2.5">
      <div data-testid={`page-reason-${p.seq}`} className="truncate font-mono text-[11px] text-zinc-500" title={p.reason}>{p.reason || (p.eligible ? "ready" : "")}</div>
    </td>
    <td className="px-3 py-2.5 text-right">
      {p.fetched_at && (
        <Button data-testid={`page-inspect-${p.seq}`} variant="ghost" size="sm" onClick={() => onInspect(p.id)}
          className="h-7 gap-1 rounded-sm px-2 font-mono text-[10px] uppercase text-zinc-400 hover:bg-[#1E2A3A] hover:text-zinc-100">
          <Eye className="h-3.5 w-3.5" /> Inspect
        </Button>
      )}
    </td>
  </tr>
);

export const ResultsTable = ({ pages, selected, setSelected, onInspect, onExport, onPublish, exporting }) => {
  const [filter, setFilter] = useState("all");
  const rows = useMemo(() => pages.filter(FILTERS[filter]), [pages, filter]);
  const eligible = useMemo(() => pages.filter((p) => p.eligible), [pages]);
  const allSelected = eligible.length > 0 && eligible.every((p) => selected.has(p.id));
  const count = (k) => pages.filter(FILTERS[k]).length;

  const toggle = (id) => setSelected((s) => {
    const n = new Set(s);
    n.has(id) ? n.delete(id) : n.add(id);
    return n;
  });
  const toggleAll = () => setSelected(allSelected ? new Set() : new Set(eligible.map((p) => p.id)));

  return (
    <section className="rise rounded-md border border-[#1E2A3A] bg-[#111720]">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#1E2A3A] px-4 py-3">
        <Tabs value={filter} onValueChange={setFilter}>
          <TabsList className="h-8 rounded-sm bg-[#0B0F14] p-0.5">
            {["all", "eligible", "skipped", "failed"].map((k) => (
              <TabsTrigger key={k} data-testid={`filter-${k}`} value={k}
                className="h-7 rounded-[3px] px-3 font-mono text-[10px] uppercase tracking-wider data-[state=active]:bg-[#1E2A3A] data-[state=active]:text-zinc-100">
                {k} <span className="ml-1.5 text-zinc-500">{count(k)}</span>
              </TabsTrigger>
            ))}
          </TabsList>
        </Tabs>
        <div className="flex items-center gap-2">
          <span data-testid="selected-count" className="font-mono text-[11px] text-zinc-400">{selected.size} selected</span>
          <Button data-testid="export-json-button" size="sm" variant="outline" disabled={!selected.size || exporting} onClick={onExport}
            className="h-8 gap-1.5 rounded-sm border-[#2E415B] bg-transparent font-mono text-[11px] uppercase tracking-wider text-zinc-200 hover:bg-[#17202C]">
            <Download className="h-3.5 w-3.5" /> Export JSON
          </Button>
          <Button data-testid="publish-bridgebot-button" size="sm" disabled={!selected.size} onClick={onPublish}
            className="h-8 gap-1.5 rounded-sm bg-emerald-500 font-mono text-[11px] font-semibold uppercase tracking-wider text-[#0B0F14] hover:bg-emerald-400">
            <Send className="h-3.5 w-3.5" /> Publish…
          </Button>
        </div>
      </div>
      <div className="thin-scroll max-h-[60vh] overflow-auto">
        <table data-testid="results-table" className="w-full min-w-[820px] table-fixed text-left">
          <colgroup>
            <col className="w-10" /><col /><col className="w-16" /><col className="w-36" /><col className="w-20" /><col className="w-[28%]" /><col className="w-24" />
          </colgroup>
          <thead className="sticky top-0 z-10 bg-[#0E141D]">
            <tr className="border-b border-[#1E2A3A] font-mono text-[10px] uppercase tracking-[0.14em] text-zinc-500">
              <th className="px-3 py-2">
                <Checkbox data-testid="select-all-checkbox" checked={allSelected} disabled={!eligible.length} onCheckedChange={toggleAll}
                  className="border-[#2E415B] data-[state=checked]:bg-emerald-500 data-[state=checked]:text-[#0B0F14]" />
              </th>
              <th className="px-3 py-2 font-normal">URL</th>
              <th className="px-3 py-2 font-normal">Level</th>
              <th className="px-3 py-2 font-normal">Status</th>
              <th className="px-3 py-2 text-right font-normal">Chars</th>
              <th className="px-3 py-2 font-normal">Reason</th>
              <th className="px-3 py-2" />
            </tr>
          </thead>
          <tbody>
            {rows.map((p) => <Row key={p.id} p={p} checked={selected.has(p.id)} onToggle={toggle} onInspect={onInspect} />)}
          </tbody>
        </table>
        {!rows.length && <div data-testid="results-empty" className="px-4 py-10 text-center font-mono text-xs text-zinc-500">Nothing here yet.</div>}
      </div>
    </section>
  );
};
