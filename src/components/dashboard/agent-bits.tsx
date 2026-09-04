import { Bot } from "lucide-react";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { cn } from "@/lib/utils";

export type AgentStatusValue = "idle" | "working" | "paused";

export const STATUS_META: Record<
  AgentStatusValue,
  { label: string; dot: string; pulse: boolean }
> = {
  idle: { label: "Disponible", dot: "bg-emerald-500", pulse: false },
  working: { label: "En cours", dot: "bg-indigo-500", pulse: true },
  paused: { label: "En pause", dot: "bg-zinc-400 dark:bg-zinc-500", pulse: false },
};

const AVATAR_TONES = [
  "bg-indigo-500/10 text-indigo-700 dark:bg-indigo-400/15 dark:text-indigo-300",
  "bg-teal-500/10 text-teal-700 dark:bg-teal-400/15 dark:text-teal-300",
  "bg-amber-500/10 text-amber-700 dark:bg-amber-400/15 dark:text-amber-300",
  "bg-rose-500/10 text-rose-700 dark:bg-rose-400/15 dark:text-rose-300",
  "bg-sky-500/10 text-sky-700 dark:bg-sky-400/15 dark:text-sky-300",
  "bg-violet-500/10 text-violet-700 dark:bg-violet-400/15 dark:text-violet-300",
];

export function avatarTone(name: string) {
  let hash = 0;
  for (let i = 0; i < name.length; i++) hash = (hash + name.charCodeAt(i)) % 997;
  return AVATAR_TONES[hash % AVATAR_TONES.length];
}

export function initials(name: string) {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
}

export function AgentAvatar({
  name,
  status,
  className,
  avatarClassName,
}: {
  name: string;
  status?: AgentStatusValue;
  className?: string;
  avatarClassName?: string;
}) {
  const meta = status ? STATUS_META[status] : undefined;
  return (
    <span className={cn("relative inline-flex shrink-0", className)}>
      <Avatar
        className={cn(
          "size-9 rounded-lg text-[13px] font-semibold",
          avatarTone(name),
          avatarClassName,
        )}
      >
        <AvatarFallback>
          {initials(name) || <Bot className="size-4" />}
        </AvatarFallback>
      </Avatar>
      {meta && (
        <span
          className={cn(
            "absolute -bottom-0.5 -right-0.5 block size-2.5 rounded-full ring-2 ring-card",
            meta.dot,
            meta.pulse && "animate-pulse",
          )}
          title={meta.label}
        />
      )}
    </span>
  );
}
