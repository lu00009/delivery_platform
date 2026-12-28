import { Badge } from "@adamago/ui/components/badge";
import type { Schemas } from "@adamago/api-client";
import { cn } from "@adamago/ui/lib/cn";
import { Thumb } from "@adamago/ui/components/thumb";
import { storeIconKeys } from "@adamago/ui/lib/store-icons";
import { Pill, Plus, Star, UtensilsCrossed, ShoppingBasket } from "lucide-react";
import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";
import type { ReactNode } from "react";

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

/** The tint behind the picture of a store without a photo: one per store type. */
export const CATEGORY_TINT: Record<MerchantCategory, string> = {
  food: "bg-accent/15",
  grocery_shop: "bg-primary/15",
  pharmacy: "bg-info/15",
};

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

/** A store in a list: its cover, and the name and facts under it (no frame around both). */
export function MerchantCard({
  merchant,
  priority = false,
}: {
  merchant: Schemas["MerchantCardOut"];
  priority?: boolean;
}) {
  const t = useTranslations("shop");
  const locale = useLocale();
  const facts = [
    t(`category.${merchant.category}`),
    formatDistance(merchant.distance_m, locale),
    t("prepTime", { minutes: merchant.prep_time_default_min }),
  ];
  return (
    <Link href={merchantHref(merchant)} className="group flex h-full flex-col gap-3 rounded-card">
      <Thumb
        src={merchant.cover_url}
        alt=""
        className={cn(
          "aspect-[2/1] w-full rounded-card border border-border transition-colors group-hover:border-border-strong",
          !merchant.cover_url && CATEGORY_TINT[merchant.category],
          !merchant.is_open_now && "opacity-60",
        )}
        iconKey={storeIconKeys[merchant.category]}
        iconSize={168}
        priority={priority}
      />
      <div className="flex gap-3">
        <MerchantLogo merchant={merchant} className="size-12" />
        <div className="flex min-w-0 flex-1 flex-col gap-0.5">
          <div className="flex items-center justify-between gap-2">
            <h3 className="min-w-0 truncate font-display text-title group-hover:underline">{merchant.name}</h3>
            <OpenBadge open={merchant.is_open_now} />
          </div>
          <p className="flex flex-wrap items-center gap-x-1.5 text-body-sm text-text-secondary">
            {merchant.rating_avg !== null ? (
              <>
                <span className="flex items-center gap-1 font-medium text-text">
                  <Star className="size-3.5 fill-current" aria-hidden />
                  {merchant.rating_avg.toFixed(1)} ({merchant.rating_count})
                </span>
                <span aria-hidden>·</span>
              </>
            ) : null}
            <span>{facts.join(" · ")}</span>
          </p>
        </div>
      </div>
    </Link>
  );
}

/** The grid of ProductTile, here and on the search page. */
export const PRODUCT_GRID = "grid grid-cols-2 gap-x-4 gap-y-6 sm:grid-cols-3 lg:grid-cols-4";
export const MERCHANT_GRID = "grid grid-cols-1 gap-x-5 gap-y-8 sm:grid-cols-2 lg:grid-cols-3";

/** A product in a grid; the link around it (class `group`) opens or adds it. */
export function ProductTile({
  name,
  priceSantim,
  imageUrl,
  iconKey,
  description,
  children,
}: {
  name: string;
  priceSantim: number;
  imageUrl: string | null;
  iconKey: string;
  description?: string | null;
  /** More facts under the price. */
  children?: ReactNode;
}) {
  return (
    <>
      <span className="relative block">
        <Thumb
          src={imageUrl}
          iconKey={iconKey}
          iconSize={120}
          alt=""
          className="aspect-[4/3] w-full rounded-card border border-border bg-surface transition-colors group-hover:border-border-strong"
        />
        {/* Only a sign that a tap adds it: the whole tile is the link. */}
        <span
          aria-hidden
          className="absolute bottom-2 right-2 flex size-8 items-center justify-center rounded-chip border border-border-strong bg-surface text-action transition-colors group-hover:border-action group-hover:bg-action group-hover:text-on-action"
        >
          <Plus className="size-4" />
        </span>
      </span>
      <span className="flex min-w-0 flex-col gap-0.5">
        <Price santim={priceSantim} className="font-display text-title" />
        <h3 className="text-body-sm font-medium">{name}</h3>
        {description ? <span className="line-clamp-2 text-body-sm text-text-secondary">{description}</span> : null}
        {children}
      </span>
    </>
  );
}

export function OpenBadge({ open }: { open: boolean }) {
  const t = useTranslations("shop");
  return <Badge tone={open ? "success" : "neutral"}>{open ? t("open") : t("closed")}</Badge>;
}

export function Price({ santim, className }: { santim: number; className?: string }) {
  const locale = useLocale();
  return <span className={`tabular-nums ${className ?? ""}`}>{formatEtb(santim, locale)}</span>;
}
