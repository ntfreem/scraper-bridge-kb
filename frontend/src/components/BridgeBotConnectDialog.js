import { useState } from "react";
import { Loader2, LogOut } from "lucide-react";
import { toast } from "sonner";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "./ui/dialog";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Label } from "./ui/label";
import { Overline } from "./StatusPill";
import { api, errorText } from "../lib/api";

const inputCls = "h-9 rounded-sm border-[#1E2A3A] bg-[#0B0F14] font-mono text-xs text-zinc-100";

export const BridgeBotConnectDialog = ({ open, onOpenChange, bb, setBb }) => {
  const [form, setForm] = useState({ base_url: "", email: "", password: "" });
  const [busy, setBusy] = useState(false);

  const connect = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      const { data } = await api.post("/bridgebot/connect", form);
      setBb(data);
      setForm((f) => ({ ...f, password: "" }));
      toast.success(`Connected to BridgeBot · ${data.instances.length} workspace(s)`);
    } catch (err) {
      toast.error(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  const disconnect = async () => {
    try {
      const { data } = await api.post("/bridgebot/disconnect");
      setBb(data);
      toast("Disconnected from BridgeBot");
    } catch (err) {
      toast.error(errorText(err));
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent data-testid="bridgebot-connect-dialog" className="rounded-md border-[#1E2A3A] bg-[#111720] sm:max-w-md">
        <DialogHeader>
          <DialogTitle className="font-heading text-lg font-bold text-zinc-100">BridgeBot connection</DialogTitle>
          <DialogDescription className="text-xs text-zinc-400">
            Optional. Used only when you publish. The login token is kept in the crawler's memory, never on disk.
          </DialogDescription>
        </DialogHeader>
        {bb?.connected ? (
          <div className="space-y-4">
            <div className="rounded-sm border border-emerald-500/30 bg-emerald-500/10 p-3">
              <Overline className="text-emerald-400">Connected</Overline>
              <div data-testid="bridgebot-connected-info" className="mt-1 font-mono text-xs text-zinc-200">{bb.email} @ {bb.base_url}</div>
              <div className="mt-1 text-xs text-zinc-400">{bb.instances.length} workspace(s): {bb.instances.map((i) => i.name).join(", ")}</div>
            </div>
            <Button data-testid="disconnect-bridgebot-button" variant="outline" onClick={disconnect} className="w-full gap-2 rounded-sm border-[#2E415B] bg-transparent font-mono text-xs uppercase">
              <LogOut className="h-3.5 w-3.5" /> Disconnect
            </Button>
          </div>
        ) : (
          <form onSubmit={connect} className="space-y-4">
            {[["base_url", "BridgeBot base URL", "https://bridgebot.example.com", "text"], ["email", "Email or username", "admin@example.com", "text"], ["password", "Password", "", "password"]].map(([k, label, ph, type]) => (
              <div key={k} className="space-y-1.5">
                <Label className="font-mono text-[10px] uppercase tracking-[0.18em] text-zinc-400">{label}</Label>
                <Input data-testid={`bridgebot-${k.replace("_", "-")}-input`} type={type} placeholder={ph} className={inputCls} value={form[k]}
                  onChange={(e) => setForm((f) => ({ ...f, [k]: e.target.value }))} autoComplete={type === "password" ? "current-password" : "off"} required />
              </div>
            ))}
            <Button data-testid="connect-bridgebot-button" type="submit" disabled={busy}
              className="w-full gap-2 rounded-sm bg-emerald-500 font-mono text-xs font-semibold uppercase text-[#0B0F14] hover:bg-emerald-400">
              {busy && <Loader2 className="h-3.5 w-3.5 animate-spin" />} Connect
            </Button>
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
};
