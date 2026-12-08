import { useEffect, useState } from "react";
import { Loader2, RefreshCw, Send } from "lucide-react";
import { toast } from "sonner";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "./ui/dialog";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Label } from "./ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "./ui/select";
import { Overline, StatusPill } from "./StatusPill";
import { api, errorText, pathOf } from "../lib/api";

const PRIORITIES = [["0", "Normal"], ["1", "Medium"], ["2", "High"]];
const lbl = "font-mono text-[10px] uppercase tracking-[0.18em] text-zinc-400";

const DiffList = ({ diff }) => (
  <div data-testid="publish-diff-list" className="thin-scroll max-h-64 overflow-y-auto rounded-sm border border-[#1E2A3A]">
    {diff.map((d) => (
      <div key={d.page_id} data-testid={`diff-row-${d.page_id}`} className="flex items-center gap-3 border-b border-[#1E2A3A] px-3 py-2 last:border-0">
        <StatusPill status={d.state} testId={`diff-state-${d.page_id}`} />
        <div className="min-w-0 flex-1">
          <div className="truncate font-mono text-[11px] text-emerald-400/90">{pathOf(d.url)}</div>
          {d.source && <div className="truncate text-[11px] text-zinc-500">keeps id {d.source.id.slice(0, 8)} · category "{d.source.category || "Uncategorized"}" · priority {d.source.priority}{d.source.is_active ? "" : " · inactive"}</div>}
          {d.note && <div className="text-[11px] text-amber-300">{d.note}</div>}
        </div>
      </div>
    ))}
  </div>
);

export const PublishDialog = ({ open, onOpenChange, bb, run, pageIds, onNeedConnect }) => {
  const [instance, setInstance] = useState("");
  const [category, setCategory] = useState("");
  const [priority, setPriority] = useState("0");
  const [diff, setDiff] = useState(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);

  useEffect(() => {
    if (open) {
      setDiff(null);
      setResult(null);
      setCategory(run?.default_category || "");
      setInstance((cur) => cur || bb?.instances?.[0]?.id || "");
    }
  }, [open, run, bb]);

  const loadDiff = async () => {
    setBusy(true);
    try {
      const { data } = await api.post(`/runs/${run.id}/bridgebot/diff`, { instance_id: instance, page_ids: pageIds });
      setDiff(data);
    } catch (e) {
      toast.error(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    if (open && bb?.connected && instance) loadDiff();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, instance, bb?.connected]);

  const publish = async () => {
    setBusy(true);
    try {
      const { data } = await api.post(`/runs/${run.id}/bridgebot/publish`, { instance_id: instance, page_ids: pageIds, category, priority: Number(priority) });
      setResult(data);
      setDiff(data.after);
      data.not_applied.length || data.errors.length ? toast.warning("Published with issues") : toast.success(`Published: ${data.imported} new, ${data.updated} updated`);
    } catch (e) {
      toast.error(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  const n = (s) => (diff || []).filter((d) => d.state === s).length;
  const pending = n("new") + n("changed");

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent data-testid="publish-dialog" className="rounded-md border-[#1E2A3A] bg-[#111720] sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle className="font-heading text-lg font-bold text-zinc-100">Publish {pageIds.length} page(s) to BridgeBot</DialogTitle>
          <DialogDescription className="text-xs text-zinc-400">
            New pages go through BridgeBot's Knowledge Base import; changed pages are refreshed in place. BridgeBot does the database writes and BM25 + vector indexing.
          </DialogDescription>
        </DialogHeader>
        {!bb?.connected ? (
          <div className="space-y-3">
            <p data-testid="publish-not-connected" className="text-sm text-zinc-400">Not connected. Crawling, review and export work without BridgeBot.</p>
            <Button data-testid="publish-connect-button" onClick={onNeedConnect} className="rounded-sm bg-emerald-500 font-mono text-xs uppercase text-[#0B0F14] hover:bg-emerald-400">Connect BridgeBot</Button>
          </div>
        ) : (
          <div className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-3">
              <div className="space-y-1.5">
                <Label className={lbl}>Workspace</Label>
                <Select value={instance} onValueChange={setInstance}>
                  <SelectTrigger data-testid="publish-workspace-select" className="h-9 rounded-sm border-[#1E2A3A] bg-[#0B0F14] text-xs"><SelectValue placeholder="Choose" /></SelectTrigger>
                  <SelectContent>{bb.instances.map((i) => <SelectItem key={i.id} value={i.id} data-testid={`workspace-option-${i.id}`}>{i.name}</SelectItem>)}</SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label className={lbl}>Category (new pages)</Label>
                <Input data-testid="publish-category-input" value={category} maxLength={80} onChange={(e) => setCategory(e.target.value)} className="h-9 rounded-sm border-[#1E2A3A] bg-[#0B0F14] font-mono text-xs" />
              </div>
              <div className="space-y-1.5">
                <Label className={lbl}>Priority (new pages)</Label>
                <Select value={priority} onValueChange={setPriority}>
                  <SelectTrigger data-testid="publish-priority-select" className="h-9 rounded-sm border-[#1E2A3A] bg-[#0B0F14] text-xs"><SelectValue /></SelectTrigger>
                  <SelectContent>{PRIORITIES.map(([v, l]) => <SelectItem key={v} value={v}>{l}</SelectItem>)}</SelectContent>
                </Select>
              </div>
            </div>
            <div className="flex items-center justify-between">
              <Overline data-testid="publish-diff-summary">{diff ? `${n("new")} new · ${n("changed")} changed · ${n("unchanged")} unchanged` : "Comparing…"}</Overline>
              <button data-testid="publish-refresh-diff" onClick={loadDiff} disabled={busy} className="flex items-center gap-1 font-mono text-[10px] uppercase text-zinc-400 hover:text-zinc-100">
                <RefreshCw className="h-3 w-3" /> Compare again
              </button>
            </div>
            {diff && <DiffList diff={diff} />}
            {result && (
              <div data-testid="publish-result" className="rounded-sm border border-[#1E2A3A] bg-[#0B0F14] p-3 font-mono text-xs text-zinc-300">
                imported {result.imported} · updated {result.updated} · unchanged {result.unchanged} · skipped by BridgeBot {result.skipped_existing} · embeddings pending {result.embeddings_pending}
                {result.errors.map((e) => <div key={e.page_id} className="text-rose-400">{e.url}: {e.error}</div>)}
                {result.not_applied.length > 0 && <div className="text-amber-300">{result.not_applied.length} page(s) still differ after publishing</div>}
              </div>
            )}
            <Button data-testid="publish-confirm-button" onClick={publish} disabled={busy || !diff || !pending}
              className="w-full gap-2 rounded-sm bg-emerald-500 font-mono text-xs font-semibold uppercase text-[#0B0F14] hover:bg-emerald-400">
              {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Send className="h-3.5 w-3.5" />}
              {pending ? `Publish ${n("new")} new + ${n("changed")} changed` : "Nothing to publish"}
            </Button>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
};
