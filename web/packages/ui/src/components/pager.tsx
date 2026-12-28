"use client";

import { ChevronLeft, ChevronRight } from "lucide-react";

import { Button } from "./button";

interface PagerProps {
  page: number;
  hasNext: boolean;
  disabled?: boolean;
  onPage: (page: number) => void;
  labels: { nav: string; page: string; previous: string; next: string };
}

/** Previous / next, for the lists the API pages without a total count. */
export function Pager({ page, hasNext, disabled = false, onPage, labels }: PagerProps) {
  return (
    <nav aria-label={labels.nav} className="flex items-center justify-between gap-3">
      <span className="text-caption text-text-secondary">{labels.page}</span>
      <span className="flex items-center gap-2">
        <Button
          type="button"
          size="sm"
          variant="secondary"
          disabled={disabled || page <= 1}
          onClick={() => {
            onPage(page - 1);
          }}
        >
          <ChevronLeft aria-hidden />
          {labels.previous}
        </Button>
        <Button
          type="button"
          size="sm"
          variant="secondary"
          disabled={disabled || !hasNext}
          onClick={() => {
            onPage(page + 1);
          }}
        >
          {labels.next}
          <ChevronRight aria-hidden />
        </Button>
      </span>
    </nav>
  );
}
