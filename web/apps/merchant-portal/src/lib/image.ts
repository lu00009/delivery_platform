"use client";

/** Longest side of an uploaded image (logo, cover, product photo). */
export const MAX_IMAGE_SIDE = 1600;
/** Longest side of the small copy that lists show: a cover fills a phone's width, a product does not. */
const THUMBNAIL_SIDE = { product_image: 600, merchant_logo: 960 } as const;
/** The API's limit for a small copy (app/modules/uploads/thumbnails.py). */
const MAX_THUMBNAIL_BYTES = 300 * 1024;
const QUALITY = 0.85;

export const IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"] as const;

function toBlob(canvas: HTMLCanvasElement, type: string): Promise<Blob | null> {
  return new Promise((resolve) => {
    canvas.toBlob(resolve, type, QUALITY);
  });
}

/** Thrown for a file that says it is an image but cannot be opened as one. */
export class UnreadableImageError extends Error {}

async function open(file: Blob): Promise<ImageBitmap> {
  try {
    return await createImageBitmap(file, { imageOrientation: "from-image" });
  } catch {
    throw new UnreadableImageError("could not open the image");
  }
}

/**
 * The image scaled down so its longest side is at most `maxSide` pixels, as
 * WebP (or JPEG where the browser cannot encode WebP). Smaller images are
 * re-encoded too, which also drops their metadata (camera, GPS position).
 */
export async function resizeImage(file: Blob, maxSide = MAX_IMAGE_SIDE): Promise<Blob> {
  const bitmap = await open(file);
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

/** The small copy of a resized public image, or undefined when it would not help or fit. */
export async function makeThumbnail(image: Blob, purpose: string): Promise<Blob | undefined> {
  if (!(purpose in THUMBNAIL_SIDE)) return undefined;
  const small = await resizeImage(image, THUMBNAIL_SIDE[purpose as keyof typeof THUMBNAIL_SIDE]);
  const useful = small.type === image.type && small.size < image.size && small.size <= MAX_THUMBNAIL_BYTES;
  return useful ? small : undefined;
}
