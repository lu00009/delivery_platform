"use client";

import { Skeleton } from "@adamago/ui/components/skeleton";
import { LoadFailed } from "@adamago/ui/components/states";
import { useTranslations } from "next-intl";

import { useErrorText } from "@/lib/errors";

/** First-load error of a page or panel, with a retry button. Inside a card, set `bare`. */
export function QueryError({ error, onRetry, bare }: { error: unknown; onRetry: () => void; bare?: boolean }) {
  const t = useTranslations("common");
  const errorText = useErrorText();
  const { message, reference } = errorText(error);
  return <LoadFailed title={message} reference={reference} retryLabel={t("retry")} onRetry={onRetry} bare={bare} />;
}

export function ListSkeleton({ rows = 4 }: { rows?: number }) {
  const t = useTranslations("common");
  return (
    <div role="status" className="flex flex-col gap-2">
      <span className="sr-only">{t("loading")}</span>
      {Array.from({ length: rows }, (_, index) => (
        <Skeleton key={index} className="h-14 rounded-card" />
      ))}
    </div>
  );
}

export function DetailSkeleton() {
  const t = useTranslations("common");
  return (
    <div role="status" className="flex flex-col gap-4">
      <span className="sr-only">{t("loading")}</span>
      <Skeleton className="h-7 w-1/3" />
      <Skeleton className="h-40 rounded-card" />
      <Skeleton className="h-40 rounded-card" />
    </div>
  );
}
