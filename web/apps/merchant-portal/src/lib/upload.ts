"use client";

import { ApiError, type Schemas, unwrap, WebErrorCode } from "@adamago/api-client";

import { api } from "./api";

export type UploadPurpose = Schemas["UploadPurpose"];

/** The API's limits (app/modules/uploads): images up to 5 MB, PDFs (documents only) up to 10 MB. */
export const MAX_IMAGE_BYTES = 5 * 1024 * 1024;
export const MAX_PDF_BYTES = 10 * 1024 * 1024;

export interface UploadResult {
  objectKey: string;
  publicUrl: string | null;
}

/** PUT the file to the presigned URL, reporting progress (0 to 1). */
function put(
  url: string,
  headers: Record<string, string>,
  body: Blob,
  onProgress: (fraction: number) => void,
  signal?: AbortSignal,
): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException("Upload cancelled", "AbortError"));
      return;
    }
    const request = new XMLHttpRequest();
    request.open("PUT", url);
    for (const [name, value] of Object.entries(headers)) request.setRequestHeader(name, value);
    request.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(event.loaded / event.total);
    };
    request.onload = () => {
      if (request.status >= 200 && request.status < 300) resolve();
      else reject(new ApiError({ status: request.status, code: "UPLOAD_FAILED", message: "Upload failed." }));
    };
    request.onerror = () => {
      reject(new ApiError({ status: 0, code: WebErrorCode.NETWORK, message: "Network error." }));
    };
    request.onabort = () => {
      reject(new DOMException("Upload cancelled", "AbortError"));
    };
    signal?.addEventListener("abort", () => {
      request.abort();
    });
    request.send(body);
  });
}

/**
 * Presign, upload straight to storage, and confirm. The result's object key is
 * then attached (logo, document, product image) with another call. A
 * `thumbnail` (the small copy lists show) is uploaded beside the file.
 */
export async function uploadFile({
  purpose,
  file,
  thumbnail,
  onProgress = () => undefined,
  signal,
}: {
  purpose: UploadPurpose;
  file: Blob;
  thumbnail?: Blob;
  onProgress?: (fraction: number) => void;
  signal?: AbortSignal;
}): Promise<UploadResult> {
  const presigned = await unwrap(
    api.POST("/api/v1/uploads/presign", {
      body: { purpose, content_type: file.type, size: file.size, thumbnail_size: thumbnail?.size },
    }),
  );
  await Promise.all([
    put(presigned.upload_url, presigned.headers, file, onProgress, signal),
    ...(thumbnail && presigned.thumbnail_upload_url
      ? [put(presigned.thumbnail_upload_url, presigned.headers, thumbnail, () => undefined, signal)]
      : []),
  ]);
  onProgress(1);
  const confirmed = await unwrap(
    api.POST("/api/v1/uploads/confirm", { body: { object_key: presigned.object_key } }),
  );
  return { objectKey: confirmed.object_key, publicUrl: confirmed.public_url };
}
