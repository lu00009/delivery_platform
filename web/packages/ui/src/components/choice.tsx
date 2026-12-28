import { cva } from "class-variance-authority";

/**
 * The look of anything picked from a few options: filter chips (`chip`) and
 * bordered radio rows or tiles (`row`).
 */
export const choiceVariants = cva("border text-body-sm transition-colors", {
  variants: {
    shape: {
      chip: "inline-flex min-h-control-sm items-center gap-2 whitespace-nowrap rounded-chip px-3",
      row: "flex min-h-control cursor-pointer items-center gap-3 rounded-input px-3 py-2",
    },
    selected: {
      true: "border-action bg-primary-soft font-medium text-on-primary-soft",
      false: "border-border-strong bg-surface text-text hover:bg-bg",
    },
  },
  defaultVariants: { shape: "row", selected: false },
});
