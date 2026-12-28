"use client";

import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import { useErrorText } from "./errors";
import { IMAGE_TYPES, makeThumbnail, resizeImage, UnreadableImageError } from "./image";
import { MAX_IMAGE_BYTES, MAX_PDF_BYTES, uploadFile, type UploadPurpose, type UploadResult } from "./upload";

/** What a file input accepts; `useUpload` refuses other files too (they can be dropped). */
export function acceptedTypes(allowPdf = false): string[] {
  return [...IMAGE_TYPES, ...(allowPdf ? ["application/pdf"] : [])];
}

/**
 * Upload one file at a time: check its type, shrink an image in the browser,
 * upload it (with its small copy) and hand the confirmed upload to `onUploaded`.
 */
export function useUpload({
  purpose,
  allowPdf = false,
  onUploaded,
}: {
  purpose: UploadPurpose;
  allowPdf?: boolean;
  onUploaded: (result: UploadResult) => Promise<unknown> | undefined;
}) {
  const t = useTranslations("upload");
  const errorText = useErrorText();
  const abort = useRef<AbortController | null>(null);
  /** 0 to 1; null when nothing is being uploaded. */
  const [progress, setProgress] = useState<number | null>(null);
  /** The chosen image itself, to show while it is being uploaded. */
  const [preview, setPreview] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Leaving the page stops the upload.
  useEffect(() => () => abort.current?.abort(), []);

  /** True when the file was uploaded and attached. */
  async function upload(file: File, attach = onUploaded): Promise<boolean> {
    setError(null);
    const isPdf = file.type === "application/pdf";
    if (!acceptedTypes(allowPdf).includes(file.type)) {
      setError(t(allowPdf ? "typeWithPdf" : "typeImage"));
      return false;
    }
    const controller = new AbortController();
    abort.current = controller;
    const cancelled = () => controller.signal.aborted;
    const localUrl = isPdf ? null : URL.createObjectURL(file);
    setPreview(localUrl);
    setProgress(0);
    try {
      const body = isPdf ? file : await resizeImage(file);
      if (body.size > (isPdf ? MAX_PDF_BYTES : MAX_IMAGE_BYTES)) {
        setError(t(isPdf ? "tooLargePdf" : "tooLargeImage"));
        return false;
      }
      const thumbnail = isPdf ? undefined : await makeThumbnail(body, purpose);
      if (cancelled()) return false;
      const result = await uploadFile({
        purpose,
        file: body,
        thumbnail,
        onProgress: setProgress,
        signal: controller.signal,
      });
      // Cancelled while the upload was being confirmed.
      if (cancelled()) return false;
      await attach(result);
      return true;
    } catch (caught) {
      // One failed file also stops its small copy, or the other way round.
      controller.abort();
      if (caught instanceof UnreadableImageError) setError(t("unreadable"));
      else if (!(caught instanceof DOMException && caught.name === "AbortError")) setError(errorText(caught).message);
      return false;
    } finally {
      setProgress(null);
      setPreview(null);
      if (localUrl) URL.revokeObjectURL(localUrl);
      abort.current = null;
    }
  }

  return { upload, cancel: () => abort.current?.abort(), progress, preview, error, setError };
}
