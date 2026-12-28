"use client";

import { EmptyState } from "@adamago/ui/components/states";
import { ChartColumn } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { useFormat } from "@/lib/format";
import { niceTicks } from "@/lib/reports";

export interface ChartPoint {
  key: string;
  label: string;
  value: number;
  /** Lines for the tooltip (already formatted). */
  details: string[];
}

const HEIGHT = 200;

/**
 * Sales as columns: one series in the primary colour (so no legend; the heading
 * says what it is), thin bars with rounded tops on one baseline, a hover or
 * focus tooltip per bar, recessive gridlines. The table under it has the same numbers.
 */
export function SalesChart({ points, label }: { points: ChartPoint[]; label: string }) {
  const t = useTranslations("reports");
  const format = useFormat();
  const [active, setActive] = useState<number | null>(null);
  const max = Math.max(0, ...points.map((p) => p.value));
  const ticks = niceTicks(max);
  const top = ticks[ticks.length - 1] ?? 1;
  const compact = (santim: number) => {
    const birr = santim / 100;
    return birr >= 10_000 ? `${format.count(Math.round(birr / 1000))}K` : format.count(birr);
  };
  const activePoint = active === null ? null : points[active];

  if (max === 0) {
    return <EmptyState bare icon={ChartColumn} title={t("noSales")} />;
  }

  return (
    <figure className="flex flex-col gap-2" aria-label={label}>
      <div className="relative flex gap-2" style={{ height: HEIGHT + 24 }}>
        {/* Y axis: round ETB ticks. */}
        <div className="relative w-12 shrink-0 text-right text-caption text-text-secondary" aria-hidden>
          {ticks.map((tick) => (
            <span key={tick} className="absolute right-0 -translate-y-1/2" style={{ top: HEIGHT - (tick / top) * HEIGHT }}>
              {compact(tick)}
            </span>
          ))}
        </div>
        <div className="relative flex-1">
          {ticks.map((tick) => (
            <div
              key={tick}
              aria-hidden
              className="absolute inset-x-0 border-t border-border"
              style={{ top: HEIGHT - (tick / top) * HEIGHT }}
            />
          ))}
          <ol className="absolute inset-x-0 top-0 flex items-end gap-[2px]" style={{ height: HEIGHT }}>
            {points.map((point, index) => (
              <li key={point.key} className="flex h-full flex-1 items-end justify-center">
                <button
                  type="button"
                  aria-label={`${point.label}: ${point.details.join(", ")}`}
                  onMouseEnter={() => { setActive(index); }}
                  onMouseLeave={() => { setActive(null); }}
                  onFocus={() => { setActive(index); }}
                  onBlur={() => { setActive(null); }}
                  className="flex h-full w-full items-end justify-center focus-visible:outline-2 focus-visible:outline-action"
                >
                  <span
                    className={`chart-bar block w-full max-w-6 rounded-t ${active === null || active === index ? "" : "opacity-60"}`}
                    style={{ height: Math.max(point.value > 0 ? 2 : 0, (point.value / top) * HEIGHT) }}
                  />
                </button>
              </li>
            ))}
          </ol>
          {/* First and last labels only: the tooltip and the table carry the rest. */}
          <div className="absolute inset-x-0 flex justify-between text-caption text-text-secondary" style={{ top: HEIGHT + 4 }} aria-hidden>
            <span>{points[0]?.label}</span>
            <span>{points[points.length - 1]?.label}</span>
          </div>
          {activePoint && active !== null ? (
            <div
              role="tooltip"
              className="pointer-events-none absolute z-10 min-w-40 -translate-x-1/2 rounded-input border border-border bg-surface p-2 text-caption shadow-float"
              style={{
                left: `${Math.min(85, Math.max(15, ((active + 0.5) / points.length) * 100))}%`,
                top: 0,
              }}
            >
              <p className="font-medium">{activePoint.label}</p>
              {activePoint.details.map((line) => (
                <p key={line} className="font-normal text-text-secondary">{line}</p>
              ))}
            </div>
          ) : null}
        </div>
      </div>
    </figure>
  );
}
