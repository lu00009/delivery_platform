import type { Schemas } from "@adamago/api-client";
import { ItemIcon } from "@adamago/ui/components/item-icon";
import { Thumb } from "@adamago/ui/components/thumb";
import { storeIconKeys } from "@adamago/ui/lib/store-icons";
import { CircleCheck, Pill, Star, UtensilsCrossed, ShoppingBasket } from "lucide-react";
import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";

import { formatDistance, formatEtb } from "@/lib/format";

type MerchantCategory = Schemas["MerchantCategory"];

export function merchantHref(merchant: { id: string; slug: string | null }): string {
  return `/m/${encodeURIComponent(merchant.slug ?? merchant.id)}`;
}

export function productHref(merchant: { id: string; slug: string | null }, productId: string): string {
  return `${merchantHref(merchant)}/p/${productId}`;
}

export function CategoryIcon({ category, className }: { category: MerchantCategory; className?: string }) {
  const Icon = category === "food" ? UtensilsCrossed : category === "pharmacy" ? Pill : ShoppingBasket;
  return <Icon className={className} aria-hidden />;
}

export function CategoryCircle({ category }: { category: MerchantCategory }) {
  return <ItemIcon iconKey={storeIconKeys[category]} size={56} />;
}

/** A store's logo in a small round-cornered square; nothing when the store has none. */
export function MerchantLogo({
  merchant,
  className,
}: {
  merchant: { logo_url: string | null; category: MerchantCategory };
  className: string;
}) {
  if (!merchant.logo_url) return null;
  return (
    <Thumb
      src={merchant.logo_url}
      alt=""
      iconKey={storeIconKeys[merchant.category]}
      iconSize={40}
      className={`shrink-0 rounded-input border border-border ${className}`}
    />
  );
}

export function MerchantCard({
  merchant,
  priority = false,
}: {
  merchant: Schemas["MerchantCardOut"];
  priority?: boolean;
}) {
  const t = useTranslations("shop");
  const locale = useLocale();
  return (
    <Link
      href={merchantHref(merchant)}
      className="group flex flex-col overflow-hidden rounded-card border border-border bg-surface shadow-card hover:border-action"
    >
      <Thumb
        src={merchant.cover_url}
        alt=""
        className="aspect-[16/9] w-full"
        iconKey={storeIconKeys[merchant.category]}
        iconSize={128}
        priority={priority}
      />
      <div className="flex gap-3 p-3">
        <MerchantLogo merchant={merchant} className="size-12" />
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <div className="flex items-start justify-between gap-2">
            <h3 className="text-title group-hover:text-action">{merchant.name}</h3>
            <OpenBadge open={merchant.is_open_now} />
          </div>
          <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-body-sm text-text-secondary">
            <span className="flex items-center gap-1">
              <CategoryIcon category={merchant.category} className="size-4" />
              {t(`category.${merchant.category}`)}
            </span>
            <span>{formatDistance(merchant.distance_m, locale)}</span>
            <span>{t("prepTime", { minutes: merchant.prep_time_default_min })}</span>
            {merchant.rating_avg !== null ? (
              <span className="flex items-center gap-1">
                <Star className="size-4" aria-hidden />
                {merchant.rating_avg.toFixed(1)} ({merchant.rating_count})
              </span>
            ) : null}
          </p>
        </div>
      </div>
    </Link>
  );
}

export function OpenBadge({ open }: { open: boolean }) {
  const t = useTranslations("shop");
  return (
    <span
      className={`inline-flex shrink-0 items-center gap-1 rounded-chip bg-surface px-2 py-0.5 text-caption font-medium ring-1 ring-inset ring-current ${
        open ? "text-success" : "text-text-secondary"
      }`}
    >
      {open ? <CircleCheck className="size-3" aria-hidden /> : null}
      {open ? t("open") : t("closed")}
    </span>
  );
}

export function Price({ santim, className }: { santim: number; className?: string }) {
  const locale = useLocale();
  return <span className={`tabular-nums ${className ?? ""}`}>{formatEtb(santim, locale)}</span>;
}
