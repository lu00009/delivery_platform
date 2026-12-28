"use client";

import { LoadFailed } from "@adamago/ui/components/states";
import { useApiErrorText } from "@adamago/ui/lib/use-api-error-toast";
import { WifiOff } from "lucide-react";
import { useTranslations } from "next-intl";
import { useSyncExternalStore } from "react";

/** A failed first load, with the localized message and a retry. */
export function LoadError({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const t = useTranslations();
  const { message, reference } = useApiErrorText()(error);
  return (
    <LoadFailed
      title={t("states.errorTitle")}
      body={message}
      reference={reference}
      retryLabel={t("common.retry")}
      onRetry={onRetry}
    />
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
    <div role="status" className="flex items-center gap-2 border-b border-border bg-surface px-4 py-2 text-body-sm">
      <WifiOff className="size-4 shrink-0 text-warning" aria-hidden />
      <span>
        <strong>{t("offlineTitle")}.</strong> {t("offlineBody")}
      </span>
    </div>
  );
}
