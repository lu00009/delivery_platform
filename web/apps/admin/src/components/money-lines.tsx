import { formatSantim } from "@/lib/format";

/** A receipt: amounts under each other on the right, the total last and bold. */
export function MoneyLines({
  lines,
  total,
}: {
  lines: { label: string; santim: number }[];
  total: { label: string; santim: number };
}) {
  return (
    <dl className="flex flex-col gap-1.5 text-body-sm">
      {lines.map((line) => (
        <div key={line.label} className="flex justify-between gap-4">
          <dt className="text-text-secondary">{line.label}</dt>
          <dd className="tabular-nums">{formatSantim(line.santim)}</dd>
        </div>
      ))}
      <div className="mt-1 flex justify-between gap-4 border-t border-border pt-2 text-title">
        <dt>{total.label}</dt>
        <dd className="tabular-nums">{formatSantim(total.santim)}</dd>
      </div>
    </dl>
  );
}
