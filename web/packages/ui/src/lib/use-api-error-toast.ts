"use client";

import { describeApiError, toApiError } from "@adamago/api-client";
import { useTranslations } from "next-intl";
import { useCallback } from "react";
import { toast } from "sonner";

export interface ApiErrorToastOptions {
  /**
   * For a code with no message of its own, show the API's English `message`
   * instead of the generic text for its HTTP status. The admin app (English
   * only) uses this; the other apps never show the server's text.
   */
  serverMessageFallback?: boolean;
}

/** Text of an error, localized from its code (or status). */
export function useApiErrorText(options: ApiErrorToastOptions = {}) {
  const t = useTranslations("errors");
  const { serverMessageFallback = false } = options;
  return useCallback(
    (error: unknown): { message: string; reference: string | null } => {
      const apiError = toApiError(error);
      const described = describeApiError(apiError);
      const message =
        described.fromStatus && serverMessageFallback && apiError.message
          ? apiError.message
          : t(described.key, described.values);
      const reference = described.requestId
        ? t("reference", { requestId: described.requestId })
        : null;
      return { message, reference };
    },
    [t, serverMessageFallback],
  );
}

/** Show an API error (envelope, network failure, timeout) as an error toast. */
export function useApiErrorToast(options: ApiErrorToastOptions = {}) {
  const errorText = useApiErrorText(options);
  return useCallback(
    (error: unknown) => {
      const { message, reference } = errorText(error);
      toast.error(message, reference ? { description: reference } : undefined);
    },
    [errorText],
  );
}
