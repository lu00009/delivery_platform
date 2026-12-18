"use client";

import { Button } from "@adamago/ui/components/button";
import { useApiErrorText } from "@adamago/ui/lib/use-api-error-toast";
import { WifiOff } from "lucide-react";
import { useTranslations } from "next-intl";
import { type ReactNode, useSyncExternalStore } from "react";

export function EmptyState({ title, body, action }: { title: string; body?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-3 rounded-card border border-dashed border-border px-4 py-10 text-center">
      <p className="text-title">{title}</p>
      {body ? <p className="max-w-sm text-body-sm text-text-secondary">{body}</p> : null}
      {action}
    </div>
  );
}

/** A failed first load, with the localized message and a retry. */
export function LoadError({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const t = useTranslations();
  const { message, reference } = useApiErrorText()(error);
  return (
    <div role="alert" className="flex flex-col items-center gap-3 rounded-card border border-border px-4 py-10 text-center">
      <p className="text-title">{t("states.errorTitle")}</p>
      <p className="max-w-sm text-body-sm text-text-secondary">{message}</p>
      {reference ? <p className="text-caption text-text-secondary">{reference}</p> : null}
      <Button variant="secondary" onClick={onRetry}>
        {t("common.retry")}
      </Button>
    </div>
  );
}

function subscribeOnline(onChange: () => void): () => void {
  window.addEventListener("online", onChange);
  window.addEventListener("offline", onChange);
  return () => {
    window.removeEventListener("online", onChange);
    window.removeEventListener("offline", onChange);
  };
}

export function useOnline(): boolean {
  return useSyncExternalStore(subscribeOnline, () => navigator.onLine, () => true);
}

/** Shown while the browser is offline; TanStack Query refetches on reconnect. */
export function OfflineBanner() {
  const t = useTranslations("states");
  const online = useOnline();
  if (online) return null;
  return (
    <div role="status" className="flex items-center gap-2 bg-warning/15 px-4 py-2 text-body-sm">
      <WifiOff className="size-5 shrink-0" aria-hidden />
      <span>
        <strong>{t("offlineTitle")}.</strong> {t("offlineBody")}
      </span>
    </div>
  );
}
