"use client";

import { Skeleton } from "@adamago/ui/components/skeleton";
import { LoadFailed } from "@adamago/ui/components/states";
import { useApiErrorText } from "@adamago/ui/lib/use-api-error-toast";
import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

/** First-load error of a detail page or panel, with a retry button. */
export function QueryError({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const t = useTranslations("table");
  const errorText = useApiErrorText({ serverMessageFallback: true });
  const { message, reference } = errorText(error);
  return <LoadFailed title={message} reference={reference} retryLabel={t("retry")} onRetry={onRetry} />;
}

export function DetailSkeleton() {
  const t = useTranslations("common");
  return (
    <div role="status" className="flex flex-col gap-5">
      <span className="sr-only">{t("loading")}</span>
      <Skeleton className="h-7 w-1/3" />
      <div className="grid gap-5 lg:grid-cols-2">
        <Skeleton className="h-48 rounded-card" />
        <Skeleton className="h-48 rounded-card" />
      </div>
      <Skeleton className="h-40 rounded-card" />
    </div>
  );
}

/** Label / value pairs of a detail card. */
export function Fields({ items }: { items: { label: string; value: ReactNode }[] }) {
  return (
    <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
      {items.map((item) => (
        <div key={item.label} className="flex min-w-0 flex-col gap-0.5">
          <dt className="text-caption text-text-secondary">{item.label}</dt>
          <dd className="break-words text-body-sm font-medium">{item.value ?? "—"}</dd>
        </div>
      ))}
    </dl>
  );
}
