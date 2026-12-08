import { useState } from "react";
import { Loader2, Play, Stethoscope } from "lucide-react";
import { toast } from "sonner";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Label } from "./ui/label";
import { Switch } from "./ui/switch";
import { ToggleGroup, ToggleGroupItem } from "./ui/toggle-group";
import { Tooltip, TooltipContent, TooltipTrigger } from "./ui/tooltip";
import { Overline } from "./StatusPill";
import { TestAccessPanel } from "./TestAccessPanel";
import { api, errorText } from "../lib/api";

const LEVELS = [
  ["1", "Start page only"],
  ["2", "Follow links one hop"],
  ["3", "Follow links two hops"],
  ["4", "Follow links three hops"],
];

const Field = ({ label, hint, children }) => (
  <div className="space-y-1.5">
    <Label className="font-mono text-[10px] uppercase tracking-[0.18em] text-zinc-400">{label}</Label>
    {children}
    {hint && <p className="text-[11px] text-zinc-500">{hint}</p>}
  </div>
);

const inputCls = "h-9 rounded-sm border-[#1E2A3A] bg-[#0B0F14] font-mono text-xs text-zinc-100 placeholder:text-zinc-600 focus-visible:ring-emerald-500/50";

export const CrawlConfigCard = ({ settings, onStarted }) => {
  const [form, setForm] = useState({ start_url: "", level: "2", path_prefix: "", page_limit: 50, render_js: false });
  const [testing, setTesting] = useState(false);
  const [starting, setStarting] = useState(false);
  const [result, setResult] = useState(null);
  const set = (k) => (v) => setForm((f) => ({ ...f, [k]: v }));
  const jsAvailable = settings?.js_rendering_available;

  const testAccess = async () => {
    if (!form.start_url.trim()) return toast.error("Enter a starting URL");
    setTesting(true);
    try {
      const { data } = await api.post("/test-access", { url: form.start_url, render_js: form.render_js });
      setResult(data);
      data.error ? toast.warning("Access test finished with a problem") : toast.success(`Access OK · HTTP ${data.status}`);
    } catch (e) {
      toast.error(errorText(e));
    } finally {
      setTesting(false);
    }
  };

  const start = async () => {
    if (!form.start_url.trim()) return toast.error("Enter a starting URL");
    setStarting(true);
    try {
      const { data } = await api.post("/runs", { ...form, level: Number(form.level), page_limit: Number(form.page_limit) || 50 });
      toast.success("Crawl started");
      onStarted(data.id);
    } catch (e) {
      toast.error(errorText(e));
    } finally {
      setStarting(false);
    }
  };

  return (
    <section data-testid="crawl-config-card" className="rise rounded-md border border-[#1E2A3A] bg-[#111720] p-5 shadow-[0_4px_20px_rgba(0,0,0,0.35)] sm:p-6">
      <div className="mb-5 flex items-end justify-between gap-4">
        <div>
          <Overline>New crawl</Overline>
          <h1 className="mt-1 font-heading text-2xl font-extrabold tracking-tight text-zinc-100 sm:text-3xl">Crawl a site into knowledge</h1>
        </div>
        <p className="hidden max-w-xs text-right text-xs text-zinc-500 md:block">Runs entirely on this machine. BridgeBot is contacted only when you publish.</p>
      </div>

      <div className="grid gap-5 lg:grid-cols-12">
        <div className="lg:col-span-12">
          <Field label="Starting URL" hint="Crawling stays on this host.">
            <Input data-testid="crawl-url-input" className={inputCls} placeholder="https://docs.example.com/" value={form.start_url}
              onChange={(e) => set("start_url")(e.target.value)} onKeyDown={(e) => e.key === "Enter" && testAccess()} />
          </Field>
        </div>
        <div className="lg:col-span-4">
          <Field label="Crawl level" hint={LEVELS[Number(form.level) - 1][1]}>
            <ToggleGroup data-testid="crawl-level-selector" type="single" value={form.level} onValueChange={(v) => v && set("level")(v)}
              className="grid grid-cols-4 gap-0 rounded-sm border border-[#1E2A3A] bg-[#0B0F14] p-0.5">
              {LEVELS.map(([v, tip]) => (
                <Tooltip key={v}>
                  <TooltipTrigger asChild>
                    <ToggleGroupItem data-testid={`crawl-level-${v}`} value={v}
                      className="h-8 rounded-[3px] font-mono text-xs text-zinc-400 aria-checked:bg-emerald-500 aria-checked:text-[#0B0F14] aria-checked:font-semibold">
                      L{v}
                    </ToggleGroupItem>
                  </TooltipTrigger>
                  <TooltipContent>{tip}</TooltipContent>
                </Tooltip>
              ))}
            </ToggleGroup>
          </Field>
        </div>
        <div className="lg:col-span-3">
          <Field label="Path restriction" hint="Only follow links under this path.">
            <Input data-testid="crawl-path-prefix-input" className={inputCls} placeholder="/docs/" value={form.path_prefix} onChange={(e) => set("path_prefix")(e.target.value)} />
          </Field>
        </div>
        <div className="lg:col-span-2">
          <Field label="Page limit" hint="Max pages fetched.">
            <Input data-testid="crawl-page-limit-input" type="number" min={1} max={2000} className={inputCls} value={form.page_limit} onChange={(e) => set("page_limit")(e.target.value)} />
          </Field>
        </div>
        <div className="lg:col-span-3">
          <Field label="JavaScript rendering" hint={jsAvailable ? "Headless Chromium; slower." : settings?.js_rendering_problem || "Unavailable."}>
            <div className="flex h-9 items-center gap-3 rounded-sm border border-[#1E2A3A] bg-[#0B0F14] px-3">
              <Switch data-testid="crawl-js-render-toggle" checked={form.render_js} disabled={!jsAvailable} onCheckedChange={set("render_js")} />
              <span className="font-mono text-[11px] uppercase text-zinc-400">{form.render_js ? "Render JS" : "Static HTML"}</span>
            </div>
          </Field>
        </div>
      </div>

      <div className="mt-6 flex flex-wrap items-center gap-3">
        <Button data-testid="test-access-button" variant="outline" onClick={testAccess} disabled={testing}
          className="h-9 gap-2 rounded-sm border-[#2E415B] bg-transparent font-mono text-xs uppercase tracking-wider text-zinc-200 hover:bg-[#17202C]">
          {testing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Stethoscope className="h-3.5 w-3.5" />} Test access
        </Button>
        <Button data-testid="start-crawl-button" onClick={start} disabled={starting}
          className="h-9 gap-2 rounded-sm bg-emerald-500 px-5 font-mono text-xs font-semibold uppercase tracking-wider text-[#0B0F14] transition-colors hover:bg-emerald-400">
          {starting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />} Start crawl
        </Button>
      </div>
      <TestAccessPanel result={result} onClose={() => setResult(null)} />
    </section>
  );
};
