import type { Id } from "@/convex/_generated/dataModel";
import { formatDistanceToNow } from "date-fns";
import { fr } from "date-fns/locale";
import { Send } from "lucide-react";
import { AgentAvatar } from "@/components/dashboard/agent-bits";
import { cn } from "@/lib/utils";

export type RecentOrder = {
  _id: Id<"orders">;
  agentName: string;
  instruction: string;
  createdAt: number;
};

export function OrdersPanel({
  orders,
  className,
}: {
  orders: RecentOrder[];
  className?: string;
}) {
  const visible = orders.slice(0, 12);

  return (
    <section className={cn("flex min-h-0 flex-col bg-sidebar/60", className)}>
      {/* Header */}
      <div className="flex shrink-0 items-center justify-between px-4 pb-2 pt-3.5">
        <div className="flex items-center gap-2.5">
          <Send className="size-4 text-foreground/50" />
          <h2 className="text-[13px] font-semibold tracking-tight">Ordres</h2>
        </div>
        {orders.length > 0 && (
          <span className="rounded-full bg-muted px-1.5 py-0.5 text-[10px] font-semibold tabular-nums text-muted-foreground">
            {orders.length}
          </span>
        )}
      </div>

      {/* Order list */}
      <div className="min-h-0 flex-1 space-y-0.5 overflow-y-auto px-2.5 pb-3">
        {visible.length === 0 ? (
          <div className="mx-1.5 flex flex-col items-center gap-1.5 rounded-xl border border-dashed border-border/80 px-3 py-5 text-center">
            <p className="text-xs leading-5 text-muted-foreground">
              Tout est calme pour l'instant. Demandez à l'Agent principal de
              lancer une mission : elle s'affichera ici.
            </p>
          </div>
        ) : (
          visible.map((order) => (
            <div
              key={order._id}
              className="group/order flex items-start gap-2.5 rounded-xl px-2 py-2 transition-colors hover:bg-card hover:shadow-xs"
            >
              <AgentAvatar
                name={order.agentName}
                avatarClassName="size-8 rounded-lg text-[11px]"
                className="mt-0.5"
              />
              <div className="min-w-0 flex-1 pt-0.5">
                <div className="flex items-baseline justify-between gap-2">
                  <p className="truncate text-[13px] font-semibold leading-tight">
                    {order.agentName}
                  </p>
                  <span className="shrink-0 text-[10px] text-muted-foreground/80">
                    {formatDistanceToNow(new Date(order.createdAt), {
                      addSuffix: true,
                      locale: fr,
                    })}
                  </span>
                </div>
                <p className="mt-1 line-clamp-2 text-xs leading-4 text-muted-foreground">
                  {order.instruction}
                </p>
              </div>
            </div>
          ))
        )}
      </div>
    </section>
  );
}
