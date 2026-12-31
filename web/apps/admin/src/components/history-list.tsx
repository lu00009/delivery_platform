import type { Tone } from "@adamago/ui/components/badge";
import { cn } from "@adamago/ui/lib/cn";

/** Steps that are over no longer wait for anyone: a "waiting" step is blue here, not amber. */
const DOTS: Record<Tone, string> = {
  neutral: "bg-text-secondary",
  info: "bg-info",
  success: "bg-success",
  warning: "bg-info",
  error: "bg-error",
};

export interface HistoryEntry {
  key: string;
  title: string;
  /** When and by whom. */
  meta: string;
  note?: string | null;
  tone: Tone;
}

/** What happened to an order or parcel, oldest first, on a line with a dot per step. */
export function HistoryList({ entries }: { entries: HistoryEntry[] }) {
  return (
    <ol className="flex flex-col">
      {entries.map((entry, index) => (
        <li key={entry.key} className="relative flex gap-3 pb-4 last:pb-0">
          {index < entries.length - 1 ? (
            <span aria-hidden className="absolute bottom-0 left-[5px] top-4 w-0.5 bg-border" />
          ) : null}
          <span aria-hidden className={cn("mt-1 size-3 shrink-0 rounded-chip", DOTS[entry.tone])} />
          <span className="flex min-w-0 flex-col gap-0.5 text-body-sm">
            <span className="font-medium">{entry.title}</span>
            <span className="text-caption text-text-secondary">{entry.meta}</span>
            {entry.note ? <span className="break-words">{entry.note}</span> : null}
          </span>
        </li>
      ))}
    </ol>
  );
}
