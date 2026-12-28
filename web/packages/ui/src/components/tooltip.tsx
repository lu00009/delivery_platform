"use client";

import { type ReactNode, useRef } from "react";

const GAP_PX = 6;

/**
 * Shows `label` under its child on hover and keyboard focus. It is a popover,
 * so neither a scrolling table nor a modal dialog can hide it. The label only
 * repeats the child's accessible name, so screen readers skip it.
 */
export function Tooltip({ label, children }: { label: string; children: ReactNode }) {
  const anchor = useRef<HTMLSpanElement>(null);
  const bubble = useRef<HTMLSpanElement>(null);

  function show() {
    const target = anchor.current?.firstElementChild;
    const element = bubble.current;
    if (!target || !element || typeof element.showPopover !== "function" || element.matches(":popover-open")) return;
    element.showPopover();
    const box = target.getBoundingClientRect();
    const { width, height } = element.getBoundingClientRect();
    const left = Math.min(Math.max(GAP_PX, box.left + box.width / 2 - width / 2), window.innerWidth - width - GAP_PX);
    const below = box.bottom + GAP_PX;
    const top = below + height > window.innerHeight ? box.top - height - GAP_PX : below;
    element.style.left = `${String(left)}px`;
    element.style.top = `${String(top)}px`;
  }

  function hide() {
    const element = bubble.current;
    if (element && typeof element.hidePopover === "function" && element.matches(":popover-open")) element.hidePopover();
  }

  return (
    <span
      ref={anchor}
      className="inline-flex"
      onPointerEnter={(event) => {
        if (event.pointerType === "mouse") show();
      }}
      onPointerLeave={hide}
      onPointerDown={hide}
      onFocus={(event) => {
        if (event.target.matches(":focus-visible")) show();
      }}
      onBlur={hide}
    >
      {children}
      <span
        ref={bubble}
        popover="manual"
        aria-hidden="true"
        className="pointer-events-none fixed inset-auto m-0 rounded-input border-0 bg-text px-2 py-1 text-caption text-surface"
      >
        {label}
      </span>
    </span>
  );
}
