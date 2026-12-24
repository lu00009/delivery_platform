"use client";

import { Button } from "@adamago/ui/components/button";
import { Upload, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useId, useRef, useState } from "react";

import { useErrorText } from "@/lib/errors";
import { IMAGE_TYPES, resizeImage } from "@/lib/image";
import { MAX_IMAGE_BYTES, MAX_PDF_BYTES, uploadFile, type UploadPurpose, type UploadResult } from "@/lib/upload";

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
}: {
  purpose: UploadPurpose;
  label: string;
  allowPdf?: boolean;
  disabled?: boolean;
  onUploaded: (result: UploadResult) => Promise<unknown> | undefined;
}) {
  const t = useTranslations("upload");
  const errorText = useErrorText();
  const inputId = useId();
  const input = useRef<HTMLInputElement>(null);
  const abort = useRef<AbortController | null>(null);
  const [progress, setProgress] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const accept = [...IMAGE_TYPES, ...(allowPdf ? ["application/pdf"] : [])];

  async function upload(file: File) {
    setError(null);
    const isPdf = file.type === "application/pdf";
    if (!accept.includes(file.type)) {
      setError(t(allowPdf ? "typeWithPdf" : "typeImage"));
      return;
    }
    const controller = new AbortController();
    abort.current = controller;
    setProgress(0);
    try {
      const body = isPdf ? file : await resizeImage(file);
      if (body.size > (isPdf ? MAX_PDF_BYTES : MAX_IMAGE_BYTES)) {
        setError(t(isPdf ? "tooLargePdf" : "tooLargeImage"));
        return;
      }
      const result = await uploadFile({ purpose, file: body, onProgress: setProgress, signal: controller.signal });
      await onUploaded(result);
    } catch (caught) {
      if (!(caught instanceof DOMException && caught.name === "AbortError")) setError(errorText(caught).message);
    } finally {
      setProgress(null);
      abort.current = null;
      if (input.current) input.current.value = "";
    }
  }

  return (
    <div className="flex flex-col gap-2">
      <input
        ref={input}
        id={inputId}
        type="file"
        accept={accept.join(",")}
        className="sr-only"
        disabled={disabled || progress !== null}
        onChange={(event) => {
          const file = event.target.files?.[0];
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
        <div className="flex items-center gap-3">
          <progress
            className="h-2 w-48 overflow-hidden rounded-full [&::-moz-progress-bar]:bg-primary [&::-webkit-progress-bar]:bg-surface-2 [&::-webkit-progress-value]:bg-primary"
            value={progress}
            max={1}
            aria-label={t("progress")}
          />
          <span className="text-caption text-text-secondary" aria-live="polite">
            {t("percent", { percent: Math.round(progress * 100) })}
          </span>
          <Button type="button" variant="ghost" size="sm" aria-label={t("cancel")} onClick={() => abort.current?.abort()}>
            <X aria-hidden />
          </Button>
        </div>
      )}
      {error ? (
        <p role="alert" className="text-body-sm text-error">
          {error}
        </p>
      ) : null}
    </div>
  );
}
