import type { Schemas } from "@adamago/api-client";
import { ItemIcon, type ItemIconKey } from "@adamago/ui/components/item-icon";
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

/** The same pictures as the category row of the customer app. */
export const categoryIconKeys: Record<MerchantCategory, ItemIconKey> = {
  food: "injera-combo",
  grocery_shop: "grocery-default",
  pharmacy: "pharmacy-default",
};

export function CategoryCircle({ category }: { category: MerchantCategory }) {
  return <ItemIcon iconKey={categoryIconKeys[category]} size={56} />;
}

/** An image with fixed size (no layout shift), or without one the item icon on a gray tile. */
export function Thumb({
  src,
  alt,
  className,
  iconKey,
  iconSize = 56,
  priority = false,
}: {
  src: string | null | undefined;
  alt: string;
  className: string;
  /** Shown when there is no image: the product's `icon_key` or the store type's. */
  iconKey: string | undefined;
  iconSize?: number;
  priority?: boolean;
}) {
  if (!src) {
    return (
      <div className={`flex items-center justify-center bg-surface-2 ${className}`} aria-hidden>
        <ItemIcon iconKey={iconKey ?? "item-default"} size={iconSize} />
      </div>
    );
  }
  return (
    // eslint-disable-next-line @next/next/no-img-element -- storage URLs; sized by the class, lazy below the fold
    <img
      src={src}
      alt={alt}
      className={`object-cover ${className}`}
      loading={priority ? "eager" : "lazy"}
      decoding="async"
      width={320}
      height={180}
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
        src={merchant.cover_url ?? merchant.logo_url}
        alt=""
        className="aspect-[16/9] w-full"
        iconKey={categoryIconKeys[merchant.category]}
        iconSize={128}
        priority={priority}
      />
      <div className="flex flex-col gap-1 p-3">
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
