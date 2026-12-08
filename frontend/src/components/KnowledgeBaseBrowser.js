import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, Eye, Loader2, RefreshCw, Search } from "lucide-react";
import { toast } from "sonner";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "./ui/select";
import { Chip, Overline, StatusPill } from "./StatusPill";
import { api, errorText, timeAgo } from "../lib/api";

const ALL = "__all__";
const NONE = "__none__";
const PRIORITY = ["Normal", "Medium", "High"];
const trigger = "h-8 rounded-sm border-[#1E2A3A] bg-[#0B0F14] text-xs";

const Filter = ({ value, onChange, options, label, testId }) => (
  <Select value={value} onValueChange={onChange}>
    <SelectTrigger data-testid={testId} className={`${trigger} w-40`}><SelectValue placeholder={label} /></SelectTrigger>
    <SelectContent>
      <SelectItem value={ALL}>{label}: all</SelectItem>
      {options.map(([v, l]) => <SelectItem key={v} value={v}>{l}</SelectItem>)}
    </SelectContent>
  </Select>
);

const counted = (entries, key) => {
  const m = new Map();
  entries.forEach((e) => {
    const k = e[key] || NONE;
    m.set(k, (m.get(k) || 0) + 1);
  });
  return [...m.entries()].sort((a, b) => b[1] - a[1]);
};

export const KnowledgeBaseBrowser = ({ bb, onNeedConnect, onInspect, instance, setInstance }) => {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [query, setQuery] = useState("");
  const [type, setType] = useState(ALL);
  const [category, setCategory] = useState(ALL);
  const [active, setActive] = useState(ALL);

  useEffect(() => {
    if (bb?.connected && !bb.instances.some((i) => i.id === instance)) setInstance(bb.instances[0]?.id || "");
  }, [bb, instance, setInstance]);

  const load = async (refresh) => {
    if (!instance) return;
    setLoading(true);
    try {
      const { data } = await api.get("/bridgebot/kb", { params: { instance_id: instance, refresh } });
      setData(data);
    } catch (e) {
      setData(null);
      toast.error(errorText(e));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    setData(null);
    setType(ALL);
    setCategory(ALL);
    if (bb?.connected && instance) load(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [instance, bb?.connected]);

  const entries = useMemo(() => data?.entries || [], [data]);
  const types = useMemo(() => counted(entries, "type"), [entries]);
  const categories = useMemo(() => counted(entries, "category"), [entries]);
  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    return entries
      .filter((e) => type === ALL || (e.type || NONE) === type)
      .filter((e) => category === ALL || (e.category || NONE) === category)
      .filter((e) => active === ALL || String(e.is_active !== false) === active)
      .filter((e) => !q || [e.title, e.url, e.category, e.snippet, e.filename, ...(e.tags || [])]
        .some((v) => typeof v === "string" && v.toLowerCase().includes(q)))
      .sort((a, b) => (b.updated_at || b.created_at || "").localeCompare(a.updated_at || a.created_at || ""));
  }, [entries, query, type, category, active]);

  if (!bb?.connected) {
    return (
      <section className="rise space-y-3 rounded-md border border-[#1E2A3A] bg-[#111720] p-6">
        <h2 className="font-heading text-lg font-bold text-zinc-100">Knowledge base</h2>
        <p data-testid="kb-not-connected" className="text-sm text-zinc-400">Connect to BridgeBot to read what is already in a workspace's knowledge base. Browsing is read-only.</p>
        <Button data-testid="kb-connect-button" onClick={onNeedConnect} className="rounded-sm bg-emerald-500 font-mono text-xs uppercase text-[#0B0F14] hover:bg-emerald-400">Connect BridgeBot</Button>
      </section>
    );
  }

  const label = (v) => (v === NONE ? "(none)" : v);

  return (
    <section data-testid="kb-browser" className="rise rounded-md border border-[#1E2A3A] bg-[#111720]">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#1E2A3A] px-4 py-3">
        <div className="flex items-center gap-3">
          <h2 className="font-heading text-lg font-bold text-zinc-100">Knowledge base</h2>
          <Chip>read-only</Chip>
        </div>
        <div className="flex items-center gap-2">
          <Select value={instance} onValueChange={setInstance}>
            <SelectTrigger data-testid="kb-workspace-select" className={`${trigger} w-56`}><SelectValue placeholder="Workspace" /></SelectTrigger>
            <SelectContent>{bb.instances.map((i) => <SelectItem key={i.id} value={i.id}>{i.name}</SelectItem>)}</SelectContent>
          </Select>
          <Button data-testid="kb-refresh-button" variant="outline" size="sm" disabled={loading || !instance} onClick={() => load(true)}
            className="h-8 gap-1.5 rounded-sm border-[#2E415B] bg-transparent font-mono text-[11px] uppercase tracking-wider text-zinc-200 hover:bg-[#17202C]">
            {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />} Refresh
          </Button>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2 border-b border-[#1E2A3A] px-4 py-3">
        <div className="relative min-w-[220px] flex-1">
          <Search className="absolute left-2.5 top-2 h-4 w-4 text-zinc-500" />
          <Input data-testid="kb-search-input" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search title, URL, category, text…"
            className="h-8 rounded-sm border-[#1E2A3A] bg-[#0B0F14] pl-8 text-xs" />
        </div>
        <Filter testId="kb-type-filter" label="Type" value={type} onChange={setType} options={types.map(([v, n]) => [v, `${label(v)} · ${n}`])} />
        <Filter testId="kb-category-filter" label="Category" value={category} onChange={setCategory} options={categories.map(([v, n]) => [v, `${label(v)} · ${n}`])} />
        <Filter testId="kb-active-filter" label="Status" value={active} onChange={setActive} options={[["true", "Active"], ["false", "Inactive"]]} />
      </div>

      {data?.capped && (
        <div data-testid="kb-capped-warning" className="flex items-start gap-2 border-b border-[#1E2A3A] bg-amber-500/10 px-4 py-2 text-xs text-amber-200">
          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          BridgeBot returns at most {data.cap.toLocaleString()} entries, so this workspace may have more than shown here.
        </div>
      )}

      <div className="flex items-center justify-between px-4 py-2">
        <Overline data-testid="kb-count">{data ? `${rows.length} of ${data.count} entries` : loading ? "Loading…" : "No listing"}</Overline>
        {data && <Overline>Fetched {timeAgo(data.fetched_at)}</Overline>}
      </div>

      <div className="thin-scroll overflow-x-auto">
        <table className="w-full table-fixed text-left">
          <thead>
            <tr className="border-y border-[#1E2A3A] font-mono text-[10px] uppercase tracking-[0.14em] text-zinc-500">
              <th className="px-3 py-2">Entry</th>
              <th className="w-24 px-3 py-2">Type</th>
              <th className="w-40 px-3 py-2">Category</th>
              <th className="w-20 px-3 py-2">Priority</th>
              <th className="w-24 px-3 py-2 text-right">Chars</th>
              <th className="w-24 px-3 py-2">Updated</th>
              <th className="w-24 px-3 py-2" />
            </tr>
          </thead>
          <tbody>
            {rows.map((e) => (
              <tr key={e.id} data-testid={`kb-row-${e.id}`} className="border-b border-[#1E2A3A] hover:bg-[#151D2A]">
                <td className="max-w-0 px-3 py-2.5">
                  <div className="flex items-center gap-1.5">
                    <span className="truncate text-xs text-zinc-200" title={e.title}>{e.title || "Untitled"}</span>
                    {e.is_active === false && <StatusPill status="cancelled" label="inactive" />}
                  </div>
                  {(e.url || e.filename) && <div className="truncate font-mono text-[11px] text-emerald-400/80" title={e.url || e.filename}>{e.url || e.filename}</div>}
                  {e.snippet && <div className="truncate text-[11px] text-zinc-500">{e.snippet}</div>}
                </td>
                <td className="px-3 py-2.5"><Chip>{e.type || "—"}</Chip></td>
                <td className="truncate px-3 py-2.5 text-xs text-zinc-400" title={e.category}>{e.category || "—"}</td>
                <td className="px-3 py-2.5 text-xs text-zinc-400">{PRIORITY[e.priority] ?? e.priority ?? "—"}</td>
                <td className="px-3 py-2.5 text-right font-mono text-[11px] text-zinc-400">{e.content_chars.toLocaleString()}</td>
                <td className="px-3 py-2.5 font-mono text-[11px] text-zinc-500">{timeAgo(e.updated_at || e.created_at) || "—"}</td>
                <td className="px-3 py-2.5 text-right">
                  <Button data-testid={`kb-inspect-${e.id}`} variant="ghost" size="sm" onClick={() => onInspect(e.id)}
                    className="h-7 gap-1 rounded-sm px-2 font-mono text-[10px] uppercase text-zinc-400 hover:bg-[#1E2A3A] hover:text-zinc-100">
                    <Eye className="h-3.5 w-3.5" /> Inspect
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {data && !rows.length && (
          <div data-testid="kb-empty" className="px-4 py-10 text-center text-sm text-zinc-500">
            {data.count ? "No entries match these filters." : "This workspace's knowledge base is empty."}
          </div>
        )}
      </div>
    </section>
  );
};
