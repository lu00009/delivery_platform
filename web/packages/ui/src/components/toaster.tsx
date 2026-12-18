"use client";

import { Toaster as Sonner, toast } from "sonner";

/** Sonner, styled with the tokens. Mounted once by AppProviders. */
export function Toaster() {
  return (
    <Sonner
      position="top-center"
      closeButton
      toastOptions={{
        unstyled: false,
        classNames: {
          toast: "!rounded-card !border !border-border !bg-surface !text-text !font-sans",
          title: "!text-body-sm !font-semibold",
          description: "!text-caption !text-text-secondary",
          error: "[&_[data-icon]]:!text-error",
          success: "[&_[data-icon]]:!text-success",
          closeButton: "!border-border !bg-surface !text-text",
        },
      }}
    />
  );
}

export { toast };
