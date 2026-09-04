import { api } from "@/convex/_generated/api";
import type { Doc } from "@/convex/_generated/dataModel";
import { useMutation } from "convex/react";
import { motion } from "framer-motion";
import {
  Bot,
  Check,
  Loader2,
  MoreHorizontal,
  Pause,
  Play,
  Plus,
  Sparkles,
} from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import {
  AgentAvatar,
  STATUS_META,
  type AgentStatusValue,
} from "@/components/dashboard/agent-bits";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";

type Agent = Doc<"agents">;
type StatusFilter = "all" | AgentStatusValue;

const FILTERS: { value: StatusFilter; label: string }[] = [
  { value: "all", label: "Tous" },
  { value: "working", label: "En cours" },
  { value: "idle", label: "Disponible" },
  { value: "paused", label: "En pause" },
];

function AddAgentDialog({
  open,
  onOpenChange,
  onCreated,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onCreated: () => void;
}) {
  const createAgent = useMutation(api.chat.createAgent);
  const [name, setName] = useState("");
  const [role, setRole] = useState("");
  const [description, setDescription] = useState("");
  const [systemPrompt, setSystemPrompt] = useState("");
  const [saving, setSaving] = useState(false);

  const canSubmit = name.trim().length > 0 && role.trim().length > 0 && !saving;

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!canSubmit) return;
    setSaving(true);
    try {
      await createAgent({
        name: name.trim(),
        role: role.trim(),
        description: description.trim() || undefined,
        systemPrompt: systemPrompt.trim() || undefined,
      });
      toast.success(`${name.trim()} a rejoint votre flotte`);
      setName("");
      setRole("");
      setDescription("");
      setSystemPrompt("");
      onOpenChange(false);
      onCreated();
    } catch (error) {
      console.error("createAgent error:", error);
      toast.error(
        error instanceof Error ? error.message : "Impossible de créer l'agent",
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Ajouter un agent</DialogTitle>
          <DialogDescription>
            Donnez-lui un nom et un rôle clair. L'Agent principal s'appuie sur
            ces informations pour planifier et répartir les ordres.
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          <div className="flex flex-col gap-2">
            <Label htmlFor="agent-name">Nom</Label>
            <Input
              id="agent-name"
              placeholder="ex. Orion"
              value={name}
              onChange={(e) => setName(e.target.value)}
              disabled={saving}
              autoFocus
            />
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor="agent-role">Rôle</Label>
            <Input
              id="agent-role"
              placeholder="ex. Recherche, Planification, Rédaction"
              value={role}
              onChange={(e) => setRole(e.target.value)}
              disabled={saving}
            />
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor="agent-notes">
              De quoi s'occupe-t-il ?{" "}
              <span className="font-normal text-muted-foreground">
                (facultatif)
              </span>
            </Label>
            <Textarea
              id="agent-notes"
              rows={2}
              placeholder="ex. Suit les lancements des concurrents et prépare des notes hebdomadaires."
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              disabled={saving}
            />
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor="agent-prompt">
              Prompt système{" "}
              <span className="font-normal text-muted-foreground">
                (facultatif)
              </span>
            </Label>
            <Textarea
              id="agent-prompt"
              rows={3}
              placeholder="ex. Tu es un analyste de recherche… Chaque mission doit produire une note structurée."
              value={systemPrompt}
              onChange={(e) => setSystemPrompt(e.target.value)}
              disabled={saving}
            />
          </div>
          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => onOpenChange(false)}
              disabled={saving}
            >
              Annuler
            </Button>
            <Button type="submit" disabled={!canSubmit}>
              {saving ? (
                <>
                  <Loader2 className="size-4 animate-spin" /> Ajout…
                </>
              ) : (
                <>
                  <Plus className="size-4" /> Ajouter
                </>
              )}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function AgentRow({ agent }: { agent: Agent }) {
  const updateStatus = useMutation(api.chat.updateAgentStatus);
  const deleteAgent = useMutation(api.chat.deleteAgent);
  const [busy, setBusy] = useState(false);
  const [confirmArchive, setConfirmArchive] = useState(false);

  const working = agent.status === "working";
  const paused = agent.status === "paused";

  const setStatus = async (status: Agent["status"]) => {
    if (busy) return;
    setBusy(true);
    try {
      await updateStatus({ agentId: agent._id, status });
      if (status === "paused") toast.success(`${agent.name} est en pause`);
      else if (status === "idle") toast.success(`${agent.name} est disponible`);
      else toast.success(`${agent.name} a repris`);
    } catch (error) {
      console.error("updateAgentStatus error:", error);
      toast.error("Impossible de mettre à jour l'agent");
    } finally {
      setBusy(false);
    }
  };

  const archive = async () => {
    if (busy) return;
    setBusy(true);
    try {
      await deleteAgent({ agentId: agent._id });
      toast.success(`${agent.name} a été archivé`);
    } catch (error) {
      console.error("deleteAgent error:", error);
      toast.error("Impossible d'archiver l'agent");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      className={cn(
        "group relative overflow-hidden rounded-xl border bg-card p-3 transition-all duration-200",
        "hover:border-border hover:shadow-xs",
        working && "border-primary/30 shadow-xs shadow-indigo-500/[0.04]",
        paused && "opacity-75",
      )}
    >
      <div className="flex items-start gap-2.5">
        <AgentAvatar name={agent.name} status={agent.status} className="mt-0.5" />

        <div className="min-w-0 flex-1 pt-0.5">
          <div className="flex items-center justify-between gap-2">
            <p className="min-w-0 flex-1 truncate text-sm font-semibold leading-tight tracking-[-0.01em]">
              {agent.name}
            </p>
            {working && (
              <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-primary/10 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-primary">
                <span className="size-1 rounded-full bg-primary" />
                En mission
              </span>
            )}
          </div>
          <p className="mt-0.5 truncate text-xs text-muted-foreground">
            {agent.role}
          </p>
          {agent.description && (
            <p
              className="mt-1 line-clamp-1 text-[11px] text-muted-foreground/70"
              title={agent.description}
            >
              {agent.description}
            </p>
          )}
        </div>

        <DropdownMenu
          onOpenChange={(open) => {
            if (!open) setConfirmArchive(false);
          }}
        >
          <DropdownMenuTrigger asChild>
            <Button
              variant="ghost"
              size="icon-sm"
              disabled={busy}
              className="-mr-1.5 -mt-0.5 text-muted-foreground opacity-100 md:opacity-0 md:group-hover:opacity-100 md:group-focus-within:opacity-100 data-[state=open]:opacity-100"
            >
              {busy ? (
                <Loader2 className="size-4 animate-spin" />
              ) : (
                <MoreHorizontal className="size-4" />
              )}
              <span className="sr-only">Actions de l'agent</span>
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-44">
            {paused ? (
              <DropdownMenuItem onSelect={() => setStatus("idle")}>
                <Play className="mr-2 size-4" /> Reprendre
              </DropdownMenuItem>
            ) : (
              <>
                {working && (
                  <DropdownMenuItem onSelect={() => setStatus("idle")}>
                    <Check className="mr-2 size-4" /> Terminer
                  </DropdownMenuItem>
                )}
                <DropdownMenuItem onSelect={() => setStatus("paused")}>
                  <Pause className="mr-2 size-4" /> Mettre en pause
                </DropdownMenuItem>
              </>
            )}
            <DropdownMenuSeparator />
            <DropdownMenuItem
              onSelect={(event) => {
                if (!confirmArchive) {
                  event.preventDefault();
                  setConfirmArchive(true);
                } else {
                  archive();
                }
              }}
              className={cn(
                "text-destructive focus:text-destructive",
                confirmArchive &&
                  "bg-destructive/10 text-destructive focus:bg-destructive/15 focus:text-destructive",
              )}
            >
              {confirmArchive ? "Cliquez à nouveau pour archiver" : "Archiver"}
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>

      {working && (
        <div className="pointer-events-none absolute inset-x-0 bottom-0 h-[2px] overflow-hidden">
          <motion.div
            className="h-full w-1/4 rounded-full bg-primary/70"
            initial={{ x: "-100%" }}
            animate={{ x: "500%" }}
            transition={{ repeat: Infinity, duration: 1.5, ease: "linear" }}
          />
        </div>
      )}
    </div>
  );
}

export function AgentsPanel({
  agents,
  onCreated,
  className,
}: {
  agents: Agent[];
  onCreated?: () => void;
  className?: string;
}) {
  const [addOpen, setAddOpen] = useState(false);
  const [filter, setFilter] = useState<StatusFilter>("all");
  const [demoBusy, setDemoBusy] = useState(false);
  const seedDemoFleet = useMutation(api.chat.seedDemoFleet);

  const visible =
    filter === "all" ? agents : agents.filter((a) => a.status === filter);
  const countFor = (status: AgentStatusValue) =>
    agents.filter((a) => a.status === status).length;

  const importDemoFleet = async () => {
    if (demoBusy) return;
    setDemoBusy(true);
    try {
      const result = await seedDemoFleet();
      if (result.created > 0) {
        toast.success(
          "Flotte de démo importée — Orion, Plume et Vigie sont prêts.",
        );
      } else {
        toast("Vous avez déjà des agents dans la flotte.");
      }
    } catch (error) {
      console.error("seedDemoFleet error:", error);
      toast.error("Impossible d'importer la flotte de démo");
    } finally {
      setDemoBusy(false);
    }
  };

  return (
    <section className={cn("flex min-h-0 flex-col", className)}>
      {/* Header */}
      <div className="flex items-center justify-between gap-2 px-4 pb-2 pt-4">
        <div className="flex items-center gap-2.5">
          <span className="relative flex size-5 items-center justify-center">
            <Bot className="size-[18px] text-foreground/70" />
          </span>
          <h2 className="text-[13px] font-semibold tracking-tight">Flotte</h2>
        </div>
        <Button
          variant="ghost"
          size="sm"
          className="h-7 gap-1 text-xs font-medium text-primary hover:text-primary"
          onClick={() => setAddOpen(true)}
        >
          <Plus className="size-3.5" /> Nouvel agent
        </Button>
      </div>

      {/* Status filter chips */}
      {agents.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 px-4 pb-3">
          {FILTERS.map((item) => {
            const active = filter === item.value;
            const count =
              item.value === "all"
                ? agents.length
                : countFor(item.value as AgentStatusValue);
            return (
              <button
                key={item.value}
                type="button"
                onClick={() => setFilter(item.value)}
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium transition-all",
                  active
                    ? "border-foreground/15 bg-card text-foreground shadow-xs"
                    : "border-transparent text-muted-foreground hover:bg-card/70 hover:text-foreground",
                )}
              >
                {item.value !== "all" && (
                  <span
                    className={cn(
                      "size-1.5 rounded-full",
                      STATUS_META[item.value as AgentStatusValue].dot,
                      item.value === "working" && "animate-pulse",
                    )}
                  />
                )}
                {item.label}
                <span
                  className={cn(
                    "tabular-nums",
                    active ? "text-muted-foreground" : "opacity-60",
                  )}
                >
                  {count}
                </span>
              </button>
            );
          })}
        </div>
      )}

      {/* Roster */}
      <div className="min-h-0 flex-1 space-y-2 overflow-y-auto px-4 pb-4">
        {agents.length === 0 ? (
          <div className="flex flex-col items-center gap-3 rounded-2xl border border-dashed border-border bg-card/40 px-4 py-8 text-center">
            <div className="flex size-10 items-center justify-center rounded-xl bg-primary/10 text-primary">
              <Bot className="size-5" />
            </div>
            <div>
              <p className="text-sm font-semibold">Aucun agent pour l'instant</p>
              <p className="mt-1 text-xs leading-5 text-muted-foreground">
                Créez des agents spécialisés : l'Agent principal planifiera et
                répartira les ordres entre eux.
              </p>
            </div>
            <div className="flex flex-col items-center gap-1.5">
              <Button
                size="sm"
                variant="outline"
                onClick={() => setAddOpen(true)}
              >
                <Plus className="size-4" /> Ajouter votre premier agent
              </Button>
              <Button
                variant="ghost"
                size="sm"
                className="text-xs font-medium text-muted-foreground hover:text-foreground"
                onClick={importDemoFleet}
                disabled={demoBusy}
              >
                {demoBusy ? (
                  <Loader2 className="size-3.5 animate-spin" />
                ) : (
                  <Sparkles className="size-3.5" />
                )}
                Importer la flotte de démo (Orion, Plume, Vigie)
              </Button>
            </div>
          </div>
        ) : visible.length === 0 ? (
          <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-border/80 px-4 py-6 text-center">
            <p className="text-xs text-muted-foreground">
              Aucun agent{" "}
              {STATUS_META[filter as AgentStatusValue].label.toLowerCase()}{" "}
              pour le moment.
            </p>
            <Button variant="ghost" size="sm" onClick={() => setFilter("all")}>
              Voir les {agents.length} agents
            </Button>
          </div>
        ) : (
          visible.map((agent) => (
            <AgentRow key={agent._id} agent={agent} />
          ))
        )}
      </div>

      <AddAgentDialog
        open={addOpen}
        onOpenChange={setAddOpen}
        onCreated={() => onCreated?.()}
      />
    </section>
  );
}
