"use client";

import { Button } from "@adamago/ui/components/button";
import { Skeleton } from "@adamago/ui/components/skeleton";
import { useApiErrorText } from "@adamago/ui/lib/use-api-error-toast";
import { useTranslations } from "next-intl";

/** First-load error of a detail page or panel, with a retry button. */
export function QueryError({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const t = useTranslations("table");
  const errorText = useApiErrorText({ serverMessageFallback: true });
  const { message, reference } = errorText(error);
  return (
    <div role="alert" className="flex flex-col items-start gap-2 rounded-card border border-border bg-surface shadow-card p-6">
      <p className="text-body">{message}</p>
      {reference ? <p className="text-caption text-text-secondary">{reference}</p> : null}
      <Button size="sm" variant="secondary" onClick={onRetry}>
        {t("retry")}
      </Button>
    </div>
  );
}

export function DetailSkeleton() {
  const t = useTranslations("common");
  return (
    <div role="status" className="flex flex-col gap-4">
      <span className="sr-only">{t("loading")}</span>
      <Skeleton className="h-8 w-1/3" />
      <Skeleton className="h-40 rounded-card" />
      <Skeleton className="h-40 rounded-card" />
    </div>
  );
}

/** Label / value pairs of a detail card. */
export function Fields({ items }: { items: { label: string; value: React.ReactNode }[] }) {
  return (
    <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
      {items.map((item) => (
        <div key={item.label} className="flex flex-col gap-1">
          <dt className="text-caption text-text-secondary">{item.label}</dt>
          <dd className="text-body-sm">{item.value ?? "—"}</dd>
        </div>
      ))}
    </dl>
  );
}
