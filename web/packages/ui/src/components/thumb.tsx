"use client";

import { useCallback, useState } from "react";

import { cn } from "../lib/cn";
import { ItemIcon } from "./item-icon";
import { Skeleton } from "./skeleton";

export interface ThumbProps {
  src: string | null | undefined;
  alt: string;
  /** Must give the size (`size-16`, or an aspect ratio and a width): the photo fills it, cropped. */
  className: string;
  /** Shown without a photo, or when it cannot be loaded: the API's `icon_key`, or the store type's. */
  iconKey: string | undefined;
  iconSize?: number;
  /** For the main image of a page: load it at once. */
  priority?: boolean;
}

/**
 * A photo in a box of fixed size: a skeleton while it loads, and the item's
 * picture when there is no photo or it fails. Never a broken image.
 */
export function Thumb(props: ThumbProps) {
  // A new photo starts again from "loading".
  return <ThumbPhoto key={props.src} {...props} />;
}

function ThumbPhoto({ src, alt, className, iconKey, iconSize = 56, priority = false }: ThumbProps) {
  const [status, setStatus] = useState<"loading" | "loaded" | "failed">("loading");
  // A photo of a server-rendered page can load, or fail, before React listens.
  const check = useCallback((image: HTMLImageElement | null) => {
    if (image?.complete) setStatus(image.naturalWidth > 0 ? "loaded" : "failed");
  }, []);

  if (!src || status === "failed") {
    return (
      <span className={cn("flex items-center justify-center overflow-hidden bg-surface-2", className)} aria-hidden>
        {/* The box is the background: no circle, whatever color `className` gives the box. */}
        <ItemIcon iconKey={iconKey ?? "item-default"} size={iconSize} className="!bg-transparent" />
      </span>
    );
  }
  return (
    <span className={cn("relative block overflow-hidden bg-surface-2", className)}>
      {status === "loading" ? <Skeleton className="absolute inset-0" /> : null}
      {/* Not next/image: storage URLs, already small, and sized by the box. */}
      <img
        ref={check}
        src={src}
        alt={alt}
        className="absolute inset-0 size-full object-cover"
        loading={priority ? "eager" : "lazy"}
        fetchPriority={priority ? "high" : undefined}
        decoding="async"
        onLoad={() => {
          setStatus("loaded");
        }}
        onError={() => {
          setStatus("failed");
        }}
      />
    </span>
  );
}
