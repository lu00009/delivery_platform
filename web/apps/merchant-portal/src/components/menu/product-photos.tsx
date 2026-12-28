"use client";

import { Button } from "@adamago/ui/components/button";
import { Thumb } from "@adamago/ui/components/thumb";
import { cn } from "@adamago/ui/lib/cn";
import { ArrowLeft, ArrowRight, ImagePlus, RefreshCw, Trash2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { type DragEvent, useEffect, useRef, useState } from "react";

import { UploadProgress } from "@/components/upload-button";
import { acceptedTypes, useUpload } from "@/lib/use-upload";

export const MAX_PHOTOS = 5;

export interface ProductPhoto {
  key: string;
  url: string | null;
}

/**
 * A product's photos: drop or choose files, see them while they upload, and
 * replace, reorder or remove them. Every photo is shown as the square
 * customers see. The form saves the result.
 */
export function ProductPhotos({
  photos,
  onChange,
  iconKey,
  onUploading,
}: {
  photos: ProductPhoto[];
  onChange: (update: (current: ProductPhoto[]) => ProductPhoto[]) => void;
  /** What customers see without a photo. */
  iconKey: string;
  /** So that the form is not saved without a photo that is on its way. */
  onUploading: (uploading: boolean) => void;
}) {
  const t = useTranslations("product");
  const tu = useTranslations("upload");
  const addInput = useRef<HTMLInputElement>(null);
  const replaceInput = useRef<HTMLInputElement>(null);
  /** The photo being replaced; null while adding. */
  const [replacing, setReplacing] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const { upload, cancel, progress, preview, error, setError } = useUpload({
    purpose: "product_image",
    onUploaded: () => undefined,
  });
  const uploading = progress !== null;
  const room = MAX_PHOTOS - photos.length;

  useEffect(() => {
    onUploading(uploading);
  }, [onUploading, uploading]);

  async function add(files: File[]) {
    setReplacing(null);
    const images = files.filter((file) => acceptedTypes().includes(file.type));
    for (const file of images.slice(0, room)) {
      const done = await upload(file, (result) => {
        onChange((current) => [...current, { key: result.objectKey, url: result.publicUrl }]);
        return undefined;
      });
      if (!done) return; // cancelled, or the error says why
    }
    if (images.length < files.length) setError(tu("typeImage"));
    else if (images.length > room) setError(t("tooManyPhotos", { max: MAX_PHOTOS }));
  }

  async function replace(key: string, file: File) {
    setReplacing(key);
    await upload(file, (result) => {
      onChange((current) =>
        current.map((photo) => (photo.key === key ? { key: result.objectKey, url: result.publicUrl } : photo)),
      );
      return undefined;
    });
    setReplacing(null);
  }

  function move(index: number, by: number) {
    onChange((current) => {
      const next = [...current];
      const [photo] = next.splice(index, 1);
      if (photo) next.splice(index + by, 0, photo);
      return next;
    });
  }

  const drop = {
    onDragOver: (event: DragEvent) => {
      event.preventDefault(); // allows dropping
      setDragging(true);
    },
    onDragLeave: () => {
      setDragging(false);
    },
    onDrop: (event: DragEvent) => {
      event.preventDefault(); // or the browser opens the file
      setDragging(false);
      if (!uploading) void add([...event.dataTransfer.files]);
    },
  };
  const tile = "aspect-square w-full rounded-input border border-border";

  return (
    <div className="flex flex-col gap-3">
      <input
        ref={addInput}
        type="file"
        multiple
        hidden
        accept={acceptedTypes().join(",")}
        onChange={(event) => {
          const files = [...(event.target.files ?? [])];
          event.target.value = ""; // so the same file can be chosen again
          if (files.length > 0) void add(files);
        }}
      />
      <input
        ref={replaceInput}
        type="file"
        hidden
        accept={acceptedTypes().join(",")}
        onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = "";
          if (file && replacing) void replace(replacing, file);
        }}
      />

      <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {photos.map((photo, index) => {
          const busy = uploading && replacing === photo.key;
          return (
            <li key={photo.key} className="flex flex-col gap-1">
              <div className="relative">
                <Thumb
                  src={busy ? preview : photo.url}
                  alt={t("imageN", { n: index + 1 })}
                  iconKey={iconKey}
                  iconSize={96}
                  className={cn(tile, busy && "opacity-60")}
                />
                {index === 0 ? (
                  <span className="absolute left-2 top-2 rounded-chip bg-surface px-2 py-0.5 text-caption font-medium">
                    {t("mainPhoto")}
                  </span>
                ) : null}
              </div>
              <span className="flex justify-between">
                <Button type="button" size="sm" variant="ghost" className="px-2" aria-label={t("moveLeft")} disabled={uploading || index === 0} onClick={() => { move(index, -1); }}>
                  <ArrowLeft aria-hidden />
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  className="px-2"
                  aria-label={t("replaceImage")}
                  title={t("replaceImage")}
                  disabled={uploading}
                  onClick={() => {
                    setReplacing(photo.key);
                    replaceInput.current?.click();
                  }}
                >
                  <RefreshCw aria-hidden />
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  className="px-2"
                  aria-label={t("removeImage")}
                  title={t("removeImage")}
                  disabled={uploading}
                  onClick={() => {
                    onChange((current) => current.filter((p) => p.key !== photo.key));
                  }}
                >
                  <Trash2 aria-hidden />
                </Button>
                <Button type="button" size="sm" variant="ghost" className="px-2" aria-label={t("moveRight")} disabled={uploading || index === photos.length - 1} onClick={() => { move(index, 1); }}>
                  <ArrowRight aria-hidden />
                </Button>
              </span>
            </li>
          );
        })}
        {uploading && replacing === null ? (
          <li>
            <Thumb src={preview} alt="" iconKey={iconKey} iconSize={96} className={cn(tile, "opacity-60")} />
          </li>
        ) : null}
        {photos.length === 0 && !uploading ? (
          <li className="flex flex-col gap-1">
            <Thumb src={null} alt="" iconKey={iconKey} iconSize={96} className={tile} />
            <p className="text-caption text-text-secondary">{t("noPhotoHint")}</p>
          </li>
        ) : null}
        {room > 0 && !uploading ? (
          <li className={photos.length === 0 ? "sm:col-span-2 lg:col-span-4" : undefined}>
            <button
              type="button"
              {...drop}
              onClick={() => addInput.current?.click()}
              className={cn(
                "flex w-full flex-col items-center justify-center gap-2 rounded-input border-2 border-dashed border-border p-3 text-center hover:border-action hover:bg-primary-soft",
                photos.length === 0 ? "h-full min-h-40" : "aspect-square",
                dragging && "border-action bg-primary-soft",
              )}
            >
              <ImagePlus aria-hidden className="size-6 text-action" />
              <span className="text-body-sm font-semibold">{photos.length === 0 ? t("dropPhotos") : t("addImage")}</span>
              {photos.length === 0 ? <span className="text-caption text-text-secondary">{t("photoTypes")}</span> : null}
            </button>
          </li>
        ) : null}
      </ul>

      {progress !== null ? <UploadProgress progress={progress} onCancel={cancel} /> : null}
      {error ? (
        <p role="alert" className="text-body-sm text-error">
          {error}
        </p>
      ) : null}
    </div>
  );
}
