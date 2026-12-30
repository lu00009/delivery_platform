"use client";

import { toApiError } from "@adamago/api-client";
import { toast } from "@adamago/ui/components/toaster";
import { useApiErrorText } from "@adamago/ui/lib/use-api-error-toast";
import { useTranslations } from "next-intl";
import { useCallback } from "react";

/** Merchant API codes with a message of their own (messages: merchantErrors.*). */
const BY_CODE = {
  INVALID_MERCHANT_STATUS: "invalidMerchantStatus",
  CATEGORY_LOCKED: "categoryLocked",
  MERCHANT_CATEGORY_DISABLED: "categoryDisabled",
  MERCHANT_INCOMPLETE: "merchantIncomplete",
  LICENSE_DOCUMENT_REQUIRED: "licenseRequired",
  DOCUMENT_ALREADY_ATTACHED: "documentAttached",
  STAFF_ALREADY_ADDED: "staffAlreadyAdded",
  PHONE_NOT_INVITABLE: "phoneNotInvitable",
  STAFF_LIMIT_REACHED: "staffLimitReached",
  CANNOT_REMOVE_OWNER: "cannotRemoveOwner",
  SECTION_NOT_EMPTY: "sectionNotEmpty",
  INVALID_PLATFORM_CATEGORY: "invalidCategory",
  INVALID_SELECTION_RANGE: "invalidSelection",
  INVALID_TRANSITION: "orderChanged",
  OUT_OF_RANGE: "outOfRange",
  UNSUPPORTED_FILE_TYPE: "unsupportedFile",
  FILE_TOO_LARGE: "fileTooLarge",
  UPLOAD_FAILED: "uploadFailed",
  UPLOAD_NOT_RECEIVED: "uploadFailed",
  UPLOAD_MISMATCH: "uploadFailed",
  PRODUCT_IMPORT_INVALID: "importInvalid",
  INVALID_DATE_RANGE: "invalidDateRange",
  PAYEE_NOT_ACTIVE: "payeeNotActive",
  PAYOUT_ACCOUNT_NOT_FOUND: "payoutAccountMissing",
  PAYOUT_ACCOUNT_UNVERIFIED: "payoutAccountUnverified",
  WITHDRAWALS_PAUSED: "withdrawalsPaused",
  WITHDRAWAL_BELOW_MINIMUM: "withdrawalBelowMinimum",
  WITHDRAWAL_LIMIT_REACHED: "withdrawalLimitReached",
  AVAILABLE_BALANCE_TOO_LOW: "availableBalanceTooLow",
} as const;

/** Localized text of an error: the merchant codes above, else the shared mapping. */
export function useErrorText() {
  const t = useTranslations("merchantErrors");
  const shared = useApiErrorText();
  return useCallback(
    (error: unknown): { message: string; reference: string | null } => {
      const apiError = toApiError(error);
      const key = (BY_CODE as Record<string, (typeof BY_CODE)[keyof typeof BY_CODE] | undefined>)[apiError.code];
      const fallback = shared(error);
      return key ? { message: t(key), reference: fallback.reference } : fallback;
    },
    [t, shared],
  );
}

/** For mutations with `meta: { silent: true }`: toast the localized error. */
export function useErrorToast() {
  const text = useErrorText();
  return useCallback(
    (error: unknown) => {
      const { message, reference } = text(error);
      toast.error(message, reference ? { description: reference } : undefined);
    },
    [text],
  );
}
