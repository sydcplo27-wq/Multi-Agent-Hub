import { cn } from "@/lib/utils";

export function BrandMark({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 64 64"
      role="img"
      aria-label="Nexus"
      className={cn("shrink-0", className)}
    >
      <rect width="64" height="64" rx="15" fill="#4f46e5" />
      <g
        stroke="#ffffff"
        strokeOpacity="0.55"
        strokeWidth="2.4"
        strokeLinecap="round"
      >
        <line x1="32" y1="32" x2="32" y2="19" />
        <line x1="32" y1="32" x2="21.2" y2="43.2" />
        <line x1="32" y1="32" x2="42.8" y2="43.2" />
      </g>
      <g fill="#ffffff">
        <circle cx="32" cy="32" r="4.6" />
        <circle cx="32" cy="19" r="3.1" />
        <circle cx="21.2" cy="43.2" r="3.1" />
        <circle cx="42.8" cy="43.2" r="3.1" />
      </g>
    </svg>
  );
}

export function BrandLockup({
  className,
  markClassName,
}: {
  className?: string;
  markClassName?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-2.5 text-foreground",
        className,
      )}
    >
      <BrandMark className={cn("size-7 rounded-[9px]", markClassName)} />
      <span className="text-[15px] font-semibold tracking-tight">
        Nexus
      </span>
    </span>
  );
}
