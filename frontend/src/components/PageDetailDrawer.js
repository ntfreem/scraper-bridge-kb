import { useEffect, useState } from "react";
import { Copy, Loader2 } from "lucide-react";
import { toast } from "sonner";
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetDescription } from "./ui/sheet";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "./ui/tabs";
import { Chip, Overline, StatusPill } from "./StatusPill";
import { api, errorText } from "../lib/api";

export const PageDetailDrawer = ({ runId, pageId, onClose }) => {
  const [page, setPage] = useState(null);

  useEffect(() => {
    setPage(null);
    if (!pageId) return;
    api.get(`/runs/${runId}/pages/${pageId}`).then((r) => setPage(r.data)).catch((e) => toast.error(errorText(e)));
  }, [runId, pageId]);

  const copy = () => navigator.clipboard?.writeText(page.text).then(() => toast.success("Text copied"));

  return (
    <Sheet open={!!pageId} onOpenChange={(o) => !o && onClose()}>
      <SheetContent data-testid="page-detail-drawer" className="thin-scroll w-full overflow-y-auto border-l border-[#1E2A3A] bg-[#111720] p-6 sm:max-w-xl md:max-w-2xl">
        {!page ? (
          <div className="flex h-40 items-center justify-center">
            <SheetTitle className="sr-only">Loading page</SheetTitle>
            <SheetDescription className="sr-only">Loading page details</SheetDescription>
            <Loader2 className="h-5 w-5 animate-spin text-zinc-500" />
          </div>
        ) : (
          <>
            <SheetHeader className="space-y-2 text-left">
              <div className="flex flex-wrap items-center gap-1.5">
                <StatusPill status={page.status} />
                <Chip>L{page.depth + 1}</Chip>
                {page.http_status && <Chip>HTTP {page.http_status}</Chip>}
                <Chip>{page.text_chars.toLocaleString()} chars</Chip>
                {page.elapsed_ms != null && <Chip>{page.elapsed_ms} ms</Chip>}
                {page.rendered ? <Chip>JS rendered</Chip> : null}
              </div>
              <SheetTitle data-testid="drawer-page-title" className="font-heading text-xl font-bold text-zinc-100">{page.title || "Untitled"}</SheetTitle>
              <SheetDescription className="break-all font-mono text-xs text-emerald-400/90">{page.final_url || page.url}</SheetDescription>
              {page.reason && <div data-testid="drawer-page-reason" className="rounded-sm border border-amber-500/30 bg-amber-500/10 px-3 py-2 font-mono text-xs text-amber-200">{page.reason}</div>}
            </SheetHeader>
            <Tabs defaultValue="text" className="mt-6">
              <TabsList className="h-8 rounded-sm bg-[#0B0F14] p-0.5">
                <TabsTrigger data-testid="drawer-tab-text" value="text" className="h-7 rounded-[3px] font-mono text-[10px] uppercase data-[state=active]:bg-[#1E2A3A]">Extracted text</TabsTrigger>
                <TabsTrigger data-testid="drawer-tab-chunks" value="chunks" className="h-7 rounded-[3px] font-mono text-[10px] uppercase data-[state=active]:bg-[#1E2A3A]">Search chunks · {page.chunks.length}</TabsTrigger>
              </TabsList>
              <TabsContent value="text" className="mt-4">
                <div className="mb-2 flex items-center justify-between">
                  <Overline>Text that will be published</Overline>
                  {page.text && (
                    <button data-testid="drawer-copy-text" onClick={copy} className="flex items-center gap-1 font-mono text-[10px] uppercase text-zinc-400 hover:text-zinc-100">
                      <Copy className="h-3 w-3" /> Copy
                    </button>
                  )}
                </div>
                <pre data-testid="drawer-page-text" className="thin-scroll max-h-[60vh] overflow-auto whitespace-pre-wrap rounded-sm border border-[#1E2A3A] bg-[#0B0F14] p-4 font-mono text-[11.5px] leading-relaxed text-zinc-300">
                  {page.text || "No text stored for this page."}
                </pre>
              </TabsContent>
              <TabsContent value="chunks" className="mt-4 space-y-3">
                <Overline>BridgeBot splits into ~900-char parts with 150-char overlap</Overline>
                {page.chunks.map((c, i) => (
                  <div key={i} data-testid={`drawer-chunk-${i + 1}`} className="rounded-sm border border-[#1E2A3A] bg-[#0B0F14]">
                    <div className="flex items-center justify-between border-b border-[#1E2A3A] px-3 py-1.5">
                      <span className="font-mono text-[10px] uppercase tracking-wider text-emerald-400">Part {i + 1}/{page.chunks.length}</span>
                      <span className="font-mono text-[10px] text-zinc-500">{c.length} chars · ~{Math.ceil(c.length / 4)} tokens</span>
                    </div>
                    <p className="whitespace-pre-wrap px-3 py-2 font-mono text-[11px] leading-relaxed text-zinc-400">{c}</p>
                  </div>
                ))}
              </TabsContent>
            </Tabs>
          </>
        )}
      </SheetContent>
    </Sheet>
  );
};
