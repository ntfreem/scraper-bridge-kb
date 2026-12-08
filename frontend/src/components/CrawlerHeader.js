import { Radar, ShieldCheck, ShieldOff, Plug, Library } from "lucide-react";
import { Button } from "./ui/button";
import { Chip } from "./StatusPill";

export const CrawlerHeader = ({ settings, bb, onOpenBridgeBot, view, onToggleKb }) => {
  const bypass = settings?.bypass;
  return (
    <header className="sticky top-0 z-40 flex h-14 items-center justify-between border-b border-[#1E2A3A] bg-[#0B0F14]/95 px-5 backdrop-blur-xl">
      <div className="flex items-center gap-3">
        <div className="flex h-8 w-8 items-center justify-center rounded-sm bg-emerald-500 text-[#0B0F14]">
          <Radar className="h-4 w-4" strokeWidth={2.5} />
        </div>
        <div className="flex items-baseline gap-2">
          <span className="font-heading text-[15px] font-extrabold tracking-tight text-zinc-100">BridgeBot Crawler</span>
          <Chip className="hidden sm:inline-flex text-emerald-400/90 border-emerald-500/20">Standalone engine</Chip>
        </div>
      </div>
      <div className="flex items-center gap-2">
        <Chip
          testId="bypass-status-pill"
          className={bypass?.configured ? "text-emerald-400 border-emerald-500/30" : "text-amber-300/90 border-amber-500/20"}
        >
          {bypass?.configured ? <ShieldCheck className="h-3 w-3" /> : <ShieldOff className="h-3 w-3" />}
          <span className="hidden md:inline">
            {bypass?.configured ? `Vercel bypass: ${bypass.origin.replace("https://", "")}` : bypass?.problem ? "Vercel bypass: misconfigured" : "Vercel bypass: off"}
          </span>
        </Chip>
        <Button
          data-testid="open-kb-button"
          variant="outline"
          size="sm"
          onClick={onToggleKb}
          className={`h-8 gap-2 rounded-sm border-[#2E415B] font-mono text-[11px] uppercase tracking-wider hover:bg-[#17202C] ${view === "kb" ? "bg-[#1E2A3A] text-zinc-100" : "bg-[#111720] text-zinc-300"}`}
        >
          <Library className="h-3.5 w-3.5" />
          {view === "kb" ? "Back to crawler" : "Knowledge base"}
        </Button>
        <Button
          data-testid="open-bridgebot-button"
          variant="outline"
          size="sm"
          onClick={onOpenBridgeBot}
          className="h-8 gap-2 rounded-sm border-[#2E415B] bg-[#111720] font-mono text-[11px] uppercase tracking-wider text-zinc-300 hover:bg-[#17202C]"
        >
          <span className={`h-1.5 w-1.5 rounded-full ${bb?.connected ? "bg-emerald-400" : "bg-zinc-600"}`} />
          <Plug className="h-3.5 w-3.5" />
          {bb?.connected ? "BridgeBot connected" : "BridgeBot (optional)"}
        </Button>
      </div>
    </header>
  );
};
