import Link from "next/link";
import { useTranslations } from "next-intl";

import { Button } from "../components/button";

/** Body of every not-found.tsx. */
export function NotFoundState({ homeHref = "/" }: { homeHref?: string }) {
  const t = useTranslations();
  return (
    <div className="mx-auto flex max-w-md flex-col items-center gap-4 px-4 py-12 text-center">
      <h1 className="font-display text-h1">{t("states.notFoundTitle")}</h1>
      <p className="text-body text-text-secondary">{t("states.notFoundBody")}</p>
      <Button asChild variant="secondary">
        <Link href={homeHref}>{t("common.backHome")}</Link>
      </Button>
    </div>
  );
}
