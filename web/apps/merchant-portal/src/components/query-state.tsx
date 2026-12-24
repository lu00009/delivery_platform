"use client";

import { Button } from "@adamago/ui/components/button";
import { Skeleton } from "@adamago/ui/components/skeleton";
import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { useErrorText } from "@/lib/errors";

/** First-load error of a page or panel, with a retry button. */
export function QueryError({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const t = useTranslations("common");
  const errorText = useErrorText();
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

export function ListSkeleton({ rows = 4 }: { rows?: number }) {
  const t = useTranslations("common");
  return (
    <div role="status" className="flex flex-col gap-3">
      <span className="sr-only">{t("loading")}</span>
      {Array.from({ length: rows }, (_, index) => (
        <Skeleton key={index} className="h-16 rounded-card" />
      ))}
    </div>
  );
}

export function EmptyState({ title, body, action }: { title: string; body?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-card border border-dashed border-border px-6 py-10 text-center">
      <p className="text-title">{title}</p>
      {body ? <p className="max-w-md text-body-sm text-text-secondary">{body}</p> : null}
      {action}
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
