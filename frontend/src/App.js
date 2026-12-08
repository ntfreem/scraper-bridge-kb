import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Toaster } from "./components/ui/sonner";
import { TooltipProvider } from "./components/ui/tooltip";
import { CrawlerHeader } from "./components/CrawlerHeader";
import { RunsSidebar } from "./components/RunsSidebar";
import { CrawlConfigCard } from "./components/CrawlConfigCard";
import { RunSummary } from "./components/RunSummary";
import { ResultsTable } from "./components/ResultsTable";
import { PageDetailDrawer } from "./components/PageDetailDrawer";
import { BridgeBotConnectDialog } from "./components/BridgeBotConnectDialog";
import { PublishDialog } from "./components/PublishDialog";
import { api, downloadExport, errorText } from "./lib/api";

const useRun = (runId) => {
  const [run, setRun] = useState(null);
  const [pages, setPages] = useState([]);
  const load = useCallback(async () => {
    if (!runId) return;
    const [r, p] = await Promise.all([api.get(`/runs/${runId}`), api.get(`/runs/${runId}/pages`)]);
    setRun(r.data);
    setPages(p.data);
    return r.data;
  }, [runId]);
  useEffect(() => {
    setRun(null);
    setPages([]);
    if (!runId) return;
    let timer;
    let alive = true;
    const tick = async () => {
      try {
        const r = await load();
        if (alive && r?.status === "running") timer = setTimeout(tick, 1200);
      } catch (e) {
        toast.error(errorText(e));
      }
    };
    tick();
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [runId, load]);
  return { run, pages };
};

export default function App() {
  const [settings, setSettings] = useState(null);
  const [bb, setBb] = useState({ connected: false, instances: [] });
  const [runs, setRuns] = useState([]);
  const [runId, setRunId] = useState(null);
  const [selected, setSelected] = useState(new Set());
  const [inspect, setInspect] = useState(null);
  const [connectOpen, setConnectOpen] = useState(false);
  const [publishOpen, setPublishOpen] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [exporting, setExporting] = useState(false);
  const { run, pages } = useRun(runId);

  const loadRuns = useCallback(() => api.get("/runs").then((r) => setRuns(r.data)).catch(() => {}), []);

  useEffect(() => {
    api.get("/settings").then((r) => setSettings(r.data)).catch((e) => toast.error(errorText(e)));
    api.get("/bridgebot/status").then((r) => setBb(r.data)).catch(() => {});
    loadRuns();
  }, [loadRuns]);

  useEffect(() => {
    setSelected(new Set());
    setCancelling(false);
  }, [runId]);

  const status = run?.status;
  useEffect(() => {
    loadRuns();
    if (status && status !== "running" && cancelling) setCancelling(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [status, run?.total]);

  const cancel = async () => {
    setCancelling(true);
    try {
      await api.post(`/runs/${runId}/cancel`);
      toast("Cancelling crawl…");
    } catch (e) {
      setCancelling(false);
      toast.error(errorText(e));
    }
  };

  const remove = async (id) => {
    try {
      await api.delete(`/runs/${id}`);
      if (id === runId) setRunId(null);
      loadRuns();
      toast("Run deleted");
    } catch (e) {
      toast.error(errorText(e));
    }
  };

  const exportJson = async () => {
    setExporting(true);
    try {
      const name = await downloadExport(runId, [...selected], run?.default_category, 0);
      toast.success(`Exported ${selected.size} page(s) · ${name}`);
    } catch (e) {
      toast.error(errorText(e));
    } finally {
      setExporting(false);
    }
  };

  return (
    <TooltipProvider delayDuration={200}>
      <div className="min-h-screen bg-[#0B0F14] text-zinc-200">
        <CrawlerHeader settings={settings} bb={bb} onOpenBridgeBot={() => setConnectOpen(true)} />
        <div className="flex flex-col lg:h-[calc(100vh-3.5rem)] lg:flex-row lg:overflow-hidden">
          <RunsSidebar runs={runs} selectedId={runId} onSelect={setRunId} onNew={() => setRunId(null)} onDelete={remove} />
          <main className="grid-texture thin-scroll flex-1 overflow-y-auto">
            <div className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:px-8 sm:py-8">
              {!runId && <CrawlConfigCard settings={settings} onStarted={(id) => { setRunId(id); loadRuns(); }} />}
              {runId && run && (
                <>
                  <RunSummary run={run} onCancel={cancel} cancelling={cancelling} />
                  <ResultsTable pages={pages} selected={selected} setSelected={setSelected} onInspect={setInspect}
                    onExport={exportJson} onPublish={() => setPublishOpen(true)} exporting={exporting} />
                </>
              )}
            </div>
          </main>
        </div>
        {runId && <PageDetailDrawer runId={runId} pageId={inspect} onClose={() => setInspect(null)} />}
        <BridgeBotConnectDialog open={connectOpen} onOpenChange={setConnectOpen} bb={bb} setBb={setBb} />
        {run && (
          <PublishDialog open={publishOpen} onOpenChange={setPublishOpen} bb={bb} run={run} pageIds={[...selected]}
            onNeedConnect={() => { setPublishOpen(false); setConnectOpen(true); }} />
        )}
        <Toaster theme="dark" position="bottom-right" />
      </div>
    </TooltipProvider>
  );
}
