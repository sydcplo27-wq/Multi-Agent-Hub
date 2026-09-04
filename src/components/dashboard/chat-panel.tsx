import { api } from "@/convex/_generated/api";
import type { Doc } from "@/convex/_generated/dataModel";
import { useAction, useMutation } from "convex/react";
import { format } from "date-fns";
import { motion } from "framer-motion";
import { ArrowUp, Sparkles } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { BrandMark } from "@/components/brand";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";

type Message = Doc<"messages">;
type Agent = Doc<"agents">;

function splitBold(text: string) {
  const parts = text.split(/\*\*(.+?)\*\*/g);
  return parts.map((part, index) =>
    index % 2 === 1 ? (
      <strong key={index} className="font-semibold">
        {part}
      </strong>
    ) : (
      <span key={index}>{part}</span>
    ),
  );
}

function TypingBubble() {
  return (
    <div className="flex items-center gap-2.5">
      <BrandMark className="size-7 rounded-lg" />
      <div className="flex items-center gap-1.5 rounded-2xl rounded-tl-sm border bg-card px-4 py-3.5 shadow-xs">
        <span className="size-1.5 animate-bounce rounded-full bg-muted-foreground/60 [animation-delay:-0.3s]" />
        <span className="size-1.5 animate-bounce rounded-full bg-muted-foreground/60 [animation-delay:-0.15s]" />
        <span className="size-1.5 animate-bounce rounded-full bg-muted-foreground/60" />
      </div>
    </div>
  );
}

export function ChatPanel({
  messages,
  agents,
}: {
  messages: Message[];
  agents: Agent[];
}) {
  const sendMessage = useMutation(api.chat.sendMessage);
  const respond = useAction(api.chat.respond);

  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const lastMessage = messages.length > 0 ? messages[messages.length - 1] : null;
  const waitingForReply = sending && lastMessage?.role === "user";
  const workingCount = agents.filter((a) => a.status === "working").length;

  useEffect(() => {
    if (waitingForReply || lastMessage) {
      bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [messages.length, waitingForReply]);

  const handleSend = async (raw: string) => {
    const content = raw.trim();
    if (!content || sending) return;
    setSending(true);
    setDraft("");
    try {
      await sendMessage({ content });
      await respond();
    } catch (error) {
      console.error("send/respond error:", error);
      toast.error(
        error instanceof Error
          ? error.message
          : "Une erreur est survenue en parlant à l'Agent principal.",
      );
    } finally {
      setSending(false);
      requestAnimationFrame(() => textareaRef.current?.focus());
    }
  };

  const suggestions: string[] =
    agents.length > 0
      ? [
          "Résumez ma flotte — qui est disponible ?",
          `Confiez une première mission à ${agents[0].name}`,
          "Que pouvez-vous faire pour moi ?",
        ]
      : [
          "Que pouvez-vous faire pour moi ?",
          "Comment constituer ma première équipe ?",
        ];

  return (
    <main className="flex min-h-0 min-w-0 flex-1 flex-col">
      {/* Conversation header */}
      <header className="flex h-14 shrink-0 items-center gap-3 border-b border-border/80 bg-card/50 px-5 backdrop-blur-sm">
        <BrandMark className="size-8 rounded-[10px] shadow-sm" />
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold leading-tight">Agent principal</p>
          <p className="truncate text-xs text-muted-foreground">
            {workingCount > 0
              ? `${workingCount} agent${workingCount === 1 ? "" : "s"} en mission · je coordonne votre flotte`
              : agents.length > 0
                ? `Coordonne votre flotte de ${agents.length} agents`
                : "Votre canal de commande — créez une flotte pour commencer"}
          </p>
        </div>
        <span className="hidden items-center gap-1.5 rounded-full border bg-card px-2.5 py-1 text-xs font-medium text-muted-foreground sm:flex">
          <span className="size-1.5 rounded-full bg-emerald-500" />
          En ligne
        </span>
      </header>

      {/* Message thread */}
      <div className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto flex min-h-full w-full max-w-3xl flex-col gap-5 px-5 py-6">
          {messages.length === 0 ? (
            <div className="flex flex-1 flex-col items-center justify-center gap-2 py-10 text-center">
              <motion.div
                initial={{ opacity: 0, scale: 0.96 }}
                animate={{ opacity: 1, scale: 1 }}
                transition={{ duration: 0.35 }}
                className="flex flex-col items-center"
              >
                <BrandMark className="size-12 rounded-2xl shadow-sm" />
                <h1 className="mt-5 text-xl font-semibold tracking-tight">
                  Parlez à votre Agent principal
                </h1>
                <p className="mt-2 max-w-md text-sm leading-6 text-muted-foreground">
                  {agents.length > 0
                    ? "Interrogez-moi sur votre flotte ou demandez-moi de planifier et de répartir le travail entre vos agents — je m'occupe du reste."
                    : "Créez vos premiers agents spécialisés dans le panneau de la flotte, puis dites-moi ce que vous voulez accomplir — je répartirai le travail."}
                </p>
              </motion.div>

              <div className="mt-6 flex flex-wrap items-center justify-center gap-2">
                {suggestions.map((suggestion) => (
                  <button
                    key={suggestion}
                    type="button"
                    onClick={() => handleSend(suggestion)}
                    disabled={sending}
                    className="rounded-full border bg-card px-3.5 py-1.5 text-[13px] text-foreground/80 transition-colors hover:border-primary/40 hover:bg-accent hover:text-foreground disabled:opacity-50"
                  >
                    {suggestion}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((message, index) => (
              <motion.div
                key={message._id}
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.22 }}
                className={cn(
                  "flex items-end gap-2.5",
                  message.role === "user" && "flex-row-reverse",
                )}
              >
                {message.role === "assistant" ? (
                  <BrandMark className="size-7 shrink-0 rounded-lg shadow-xs" />
                ) : (
                  <div className="size-7 shrink-0 rounded-full bg-secondary ring-1 ring-inset ring-border" />
                )}
                <div
                  className={cn(
                    "flex max-w-[78%] flex-col",
                    message.role === "user" && "items-end",
                  )}
                >
                  <div
                    className={cn(
                      "whitespace-pre-wrap px-4 py-2.5 text-sm leading-relaxed shadow-xs",
                      message.role === "assistant"
                        ? "rounded-2xl rounded-tl-md border bg-card text-foreground"
                        : "rounded-2xl rounded-tr-md bg-primary text-primary-foreground",
                    )}
                  >
                    {message.role === "assistant" ? (
                      splitBold(message.content)
                    ) : (
                      <span>{message.content}</span>
                    )}
                  </div>
                  <p
                    className={cn(
                      "mt-1.5 px-1 text-[11px] text-muted-foreground",
                      message.role === "user" && "text-right",
                    )}
                  >
                    {message.role === "assistant" ? "Agent principal" : "Vous"} ·{" "}
                    {format(new Date(message._creationTime), "HH:mm")}
                  </p>
                  {message.role === "assistant" &&
                    index === messages.length - 1 && (
                      <div className="sr-only">Dernière réponse</div>
                    )}
                </div>
              </motion.div>
            ))
          )}

          {waitingForReply && <TypingBubble />}
          <div ref={bottomRef} />
        </div>
      </div>

      {/* Composer */}
      <div className="shrink-0 border-t border-border/80 bg-background/80 px-5 py-4 backdrop-blur-sm">
        <form
          onSubmit={(event) => {
            event.preventDefault();
            handleSend(draft);
          }}
          className="mx-auto w-full max-w-3xl"
        >
          <div className="flex items-end gap-2 rounded-2xl border bg-card p-2 shadow-sm transition-shadow focus-within:border-ring/70 focus-within:shadow-md">
            <Textarea
              ref={textareaRef}
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey) {
                  event.preventDefault();
                  event.currentTarget.form?.requestSubmit();
                }
              }}
              placeholder={`Écrire à l'Agent principal${agents.length ? " — ex. « Demandez à votre agent de recherche de préparer une note »" : "…"}`}
              rows={1}
              style={{ minHeight: 0 }}
              disabled={sending}
              className="max-h-40 min-h-0 flex-1 resize-none border-0 bg-transparent px-2 py-1.5 text-sm shadow-none focus-visible:ring-0 disabled:opacity-70"
            />
            <Button
              type="submit"
              size="icon"
              disabled={sending || draft.trim().length === 0}
              className="shrink-0 rounded-xl"
              aria-label="Envoyer le message"
            >
              {sending ? (
                <span className="size-4 animate-pulse rounded-full border-2 border-primary-foreground/60 border-t-transparent" />
              ) : (
                <ArrowUp className="size-4" />
              )}
            </Button>
          </div>
          <p className="mt-1.5 px-1 text-center text-[11px] text-muted-foreground">
            <Sparkles className="mr-1 inline size-3 align-[-1px]" />
            Entrée pour envoyer · Maj+Entrée pour un saut de ligne ·
            L'Agent principal planifie et répartit les ordres de votre flotte
          </p>
        </form>
      </div>
    </main>
  );
}
