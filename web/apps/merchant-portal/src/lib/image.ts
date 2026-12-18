"use client";

/** Longest side of an uploaded image (logo, cover, product photo). */
export const MAX_IMAGE_SIDE = 1600;
const QUALITY = 0.85;

export const IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"] as const;

function toBlob(canvas: HTMLCanvasElement, type: string): Promise<Blob | null> {
  return new Promise((resolve) => {
    canvas.toBlob(resolve, type, QUALITY);
  });
}

/**
 * The image scaled down so its longest side is at most `maxSide` pixels, as
 * WebP (or JPEG where the browser cannot encode WebP). Smaller images are
 * re-encoded too, which also drops their metadata (camera, GPS position).
 */
export async function resizeImage(file: Blob, maxSide = MAX_IMAGE_SIDE): Promise<Blob> {
  const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
  try {
    const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(bitmap.width * scale));
    canvas.height = Math.max(1, Math.round(bitmap.height * scale));
    const context = canvas.getContext("2d");
    if (!context) throw new Error("canvas 2d context unavailable");
    context.imageSmoothingQuality = "high";
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    const webp = await toBlob(canvas, "image/webp");
    if (webp?.type === "image/webp") return webp;
    const jpeg = await toBlob(canvas, "image/jpeg");
    if (!jpeg) throw new Error("could not encode the image");
    return jpeg;
  } finally {
    bitmap.close();
  }
}
