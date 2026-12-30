"use client";

import { Pager as PagerButtons } from "@adamago/ui/components/pager";
import { useTranslations } from "next-intl";

/** Previous / next under a list; nothing when it fits on one page. */
export function ListPager({ page, hasNext, onPage }: { page: number; hasNext: boolean; onPage: (page: number) => void }) {
  const t = useTranslations("reports");
  if (page === 1 && !hasNext) return null;
  return (
    <PagerButtons
      page={page}
      hasNext={hasNext}
      onPage={onPage}
      labels={{ nav: t("pages"), page: t("page", { page }), previous: t("previous"), next: t("next") }}
    />
  );
}
