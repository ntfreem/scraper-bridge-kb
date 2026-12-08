import { useEffect, useState } from "react";
import { Copy, Loader2 } from "lucide-react";
import { toast } from "sonner";
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetDescription } from "./ui/sheet";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "./ui/tabs";
import { Chip, Overline, StatusPill } from "./StatusPill";
import { api, errorText } from "../lib/api";

const PRIORITY = ["Normal", "Medium", "High"];
const tab = "h-7 rounded-[3px] font-mono text-[10px] uppercase data-[state=active]:bg-[#1E2A3A]";

export const KbEntryDrawer = ({ instanceId, sourceId, onClose }) => {
  const [entry, setEntry] = useState(null);

  useEffect(() => {
    setEntry(null);
    if (!sourceId) return;
    api.get(`/bridgebot/kb/${encodeURIComponent(sourceId)}`, { params: { instance_id: instanceId } })
      .then((r) => setEntry(r.data))
      .catch((e) => {
        toast.error(errorText(e));
        onClose();
      });
  }, [instanceId, sourceId, onClose]);

  const copy = () => navigator.clipboard?.writeText(entry.content).then(() => toast.success("Text copied"));

  return (
    <Sheet open={!!sourceId} onOpenChange={(o) => !o && onClose()}>
      <SheetContent data-testid="kb-entry-drawer" className="thin-scroll w-full overflow-y-auto border-l border-[#1E2A3A] bg-[#111720] p-6 sm:max-w-xl md:max-w-2xl">
        {!entry ? (
          <div className="flex h-40 items-center justify-center">
            <SheetTitle className="sr-only">Loading entry</SheetTitle>
            <SheetDescription className="sr-only">Loading knowledge base entry</SheetDescription>
            <Loader2 className="h-5 w-5 animate-spin text-zinc-500" />
          </div>
        ) : (
          <>
            <SheetHeader className="space-y-2 text-left">
              <div className="flex flex-wrap items-center gap-1.5">
                <Chip>{entry.type || "unknown type"}</Chip>
                {entry.is_active === false ? <StatusPill status="cancelled" label="inactive" /> : <StatusPill status="ok" label="active" />}
                <Chip>{entry.category || "no category"}</Chip>
                <Chip>priority {PRIORITY[entry.priority] ?? entry.priority ?? "—"}</Chip>
                <Chip>{entry.content_chars.toLocaleString()} chars</Chip>
                {(entry.tags || []).map((t) => <Chip key={t} className="text-cyan-300">#{t}</Chip>)}
              </div>
              <SheetTitle data-testid="kb-entry-title" className="font-heading text-xl font-bold text-zinc-100">{entry.title || "Untitled"}</SheetTitle>
              <SheetDescription className="break-all font-mono text-xs text-emerald-400/90">{entry.url || entry.filename || `id ${entry.id}`}</SheetDescription>
              <div className="font-mono text-[10px] text-zinc-500">
                id {entry.id}{entry.created_at ? ` · created ${entry.created_at.slice(0, 10)}` : ""}{entry.updated_at ? ` · updated ${entry.updated_at.slice(0, 10)}` : ""}
              </div>
            </SheetHeader>
            <Tabs defaultValue="text" className="mt-6">
              <TabsList className="h-8 rounded-sm bg-[#0B0F14] p-0.5">
                <TabsTrigger value="text" className={tab}>Stored text</TabsTrigger>
                <TabsTrigger value="chunks" className={tab}>Search chunks · {entry.chunks.length}</TabsTrigger>
              </TabsList>
              <TabsContent value="text" className="mt-4">
                <div className="mb-2 flex items-center justify-between">
                  <Overline>Text stored in BridgeBot</Overline>
                  {entry.content && (
                    <button onClick={copy} className="flex items-center gap-1 font-mono text-[10px] uppercase text-zinc-400 hover:text-zinc-100">
                      <Copy className="h-3 w-3" /> Copy
                    </button>
                  )}
                </div>
                <pre data-testid="kb-entry-text" className="thin-scroll max-h-[60vh] overflow-auto whitespace-pre-wrap rounded-sm border border-[#1E2A3A] bg-[#0B0F14] p-4 font-mono text-[11.5px] leading-relaxed text-zinc-300">
                  {entry.content || "This entry has no text."}
                </pre>
              </TabsContent>
              <TabsContent value="chunks" className="mt-4 space-y-3">
                <Overline>Estimated with BridgeBot's chunker (~900 chars, 150 overlap); not read from ParadeDB</Overline>
                {entry.chunks.map((c, i) => (
                  <div key={i} className="rounded-sm border border-[#1E2A3A] bg-[#0B0F14]">
                    <div className="flex items-center justify-between border-b border-[#1E2A3A] px-3 py-1.5">
                      <span className="font-mono text-[10px] uppercase tracking-wider text-emerald-400">Part {i + 1}/{entry.chunks.length}</span>
                      <span className="font-mono text-[10px] text-zinc-500">{c.length} chars</span>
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
