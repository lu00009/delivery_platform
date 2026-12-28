"use client";

import { useTranslations } from "next-intl";
import { useEffect } from "react";

import { Button } from "../components/button";
import { useApiErrorText } from "../lib/use-api-error-toast";

/**
 * Body of every error.tsx. Shows the localized message for the error (an
 * `ApiError` thrown by `unwrap`, or anything else), a retry button, and the
 * reference: the API's request id, or Next.js's digest for a server error.
 */
export function ErrorState({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  const t = useTranslations();
  const errorText = useApiErrorText();
  const { message, reference } = errorText(error);
  // Errors from server components reach the browser without their details, only a digest.
  const shownReference =
    reference ?? (error.digest ? t("errors.reference", { requestId: error.digest }) : null);

  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <div role="alert" className="mx-auto flex max-w-md flex-col items-center gap-3 px-4 py-16 text-center">
      <h1 className="font-display text-h1">{t("states.errorTitle")}</h1>
      <p className="text-body-sm text-text-secondary">{message}</p>
      {shownReference ? <p className="text-caption text-text-secondary">{shownReference}</p> : null}
      <Button variant="secondary" onClick={reset}>{t("common.retry")}</Button>
    </div>
  );
}
