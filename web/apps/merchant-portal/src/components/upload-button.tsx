"use client";

import { FieldError } from "@adamago/ui/components/field";
import { Button } from "@adamago/ui/components/button";
import { Upload, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useId, useRef } from "react";

import type { UploadPurpose, UploadResult } from "@/lib/upload";
import { acceptedTypes, useUpload } from "@/lib/use-upload";

/**
 * Pick a file, (for images) shrink it to 1600 px in the browser, upload it with
 * a progress bar and hand the confirmed upload to `onUploaded`.
 */
export function UploadButton({
  purpose,
  label,
  allowPdf = false,
  disabled,
  onUploaded,
  onPreview,
}: {
  purpose: UploadPurpose;
  label: string;
  allowPdf?: boolean;
  disabled?: boolean;
  onUploaded: (result: UploadResult) => Promise<unknown> | undefined;
  /** The chosen image while it is being uploaded (an object URL), then null. */
  onPreview?: (url: string | null) => void;
}) {
  const inputId = useId();
  const input = useRef<HTMLInputElement>(null);
  const { upload, cancel, progress, preview, error } = useUpload({ purpose, allowPdf, onUploaded });

  useEffect(() => {
    onPreview?.(preview);
  }, [onPreview, preview]);

  return (
    <div className="flex flex-col gap-2">
      <input
        ref={input}
        id={inputId}
        type="file"
        accept={acceptedTypes(allowPdf).join(",")}
        className="sr-only"
        disabled={disabled || progress !== null}
        onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = ""; // so the same file can be chosen again
          if (file) void upload(file);
        }}
      />
      {progress === null ? (
        <Button
          type="button"
          variant="secondary"
          size="sm"
          disabled={disabled}
          className="self-start"
          onClick={() => input.current?.click()}
        >
          <Upload aria-hidden />
          {label}
        </Button>
      ) : (
        <UploadProgress progress={progress} onCancel={cancel} />
      )}
      {error ? (
        <FieldError>
          {error}
        </FieldError>
      ) : null}
    </div>
  );
}

export function UploadProgress({ progress, onCancel }: { progress: number; onCancel: () => void }) {
  const t = useTranslations("upload");
  return (
    <div className="flex items-center gap-3">
      <progress
        className="h-1.5 w-48 min-w-0 shrink overflow-hidden rounded-chip [&::-moz-progress-bar]:bg-primary [&::-webkit-progress-bar]:bg-surface-2 [&::-webkit-progress-value]:bg-primary"
        value={progress}
        max={1}
        aria-label={t("progress")}
      />
      <span className="text-caption text-text-secondary" aria-live="polite">
        {t("percent", { percent: Math.round(progress * 100) })}
      </span>
      <Button type="button" variant="ghost" size="sm" aria-label={t("cancel")} onClick={onCancel}>
        <X aria-hidden />
      </Button>
    </div>
  );
}
