import { AlertTriangle, CheckCircle2, X } from "lucide-react";
import { Chip, Overline } from "./StatusPill";

export const TestAccessPanel = ({ result, onClose }) => {
  if (!result) return null;
  const good = result.status && result.status < 400 && !result.error;
  return (
    <div data-testid="test-access-result" className="rise mt-5 rounded-md border border-[#1E2A3A] bg-[#0E141D]">
      <div className="flex items-center justify-between border-b border-[#1E2A3A] px-4 py-2.5">
        <div className="flex items-center gap-2">
          {good ? <CheckCircle2 className="h-4 w-4 text-emerald-400" /> : <AlertTriangle className="h-4 w-4 text-amber-400" />}
          <Overline className="text-zinc-300">Test access</Overline>
          <Chip testId="test-access-status" className={good ? "text-emerald-400" : "text-rose-400"}>
            HTTP {result.status ?? "—"}
          </Chip>
          {result.rendered && <Chip>JS rendered</Chip>}
          {result.used_bypass && <Chip className="text-emerald-400">bypass sent</Chip>}
          <Chip>{result.elapsed_ms} ms</Chip>
          {result.redirects > 0 && <Chip>{result.redirects} redirect(s)</Chip>}
        </div>
        <button data-testid="test-access-close" onClick={onClose} className="text-zinc-500 hover:text-zinc-200" aria-label="Close">
          <X className="h-4 w-4" />
        </button>
      </div>
      <div className="space-y-3 px-4 py-4">
        {result.error && (
          <div data-testid="test-access-error" className="rounded-sm border border-rose-500/30 bg-rose-500/10 px-3 py-2 font-mono text-xs text-rose-300">
            {result.error}
          </div>
        )}
        <div className="grid gap-3 sm:grid-cols-[110px_1fr]">
          <Overline>Title</Overline>
          <div data-testid="test-access-title" className="text-sm text-zinc-100">{result.title || "—"}</div>
          <Overline>Final URL</Overline>
          <div className="break-all font-mono text-xs text-emerald-400/90">{result.final_url}</div>
          <Overline>Content</Overline>
          <div className="font-mono text-xs text-zinc-400">
            {result.content_type || "—"} · {result.text_chars.toLocaleString()} chars · {result.links} links
          </div>
        </div>
        {result.text_preview && (
          <pre
            data-testid="test-access-preview"
            className="thin-scroll max-h-48 overflow-auto whitespace-pre-wrap rounded-sm border border-[#1E2A3A] bg-[#0B0F14] p-3 font-mono text-[11.5px] leading-relaxed text-zinc-300"
          >
            {result.text_preview}
          </pre>
        )}
      </div>
    </div>
  );
};
