import { Notice } from "@adamago/ui/components/notice";
import { Thumb } from "@adamago/ui/components/thumb";
import Link from "next/link";
import { permanentRedirect } from "next/navigation";
import type { Metadata } from "next";
import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";

import { AddToCartForm } from "@/components/add-to-cart";
import { merchantHref, OpenBadge, Price, productHref } from "@/components/cards";
import { SiteFooter, SiteHeader } from "@/components/site-header";
import { OfflineBanner } from "@/components/states";
import { getProduct } from "@/lib/public-fetch";

export const revalidate = 60;

export function generateStaticParams() {
  return [];
}

type Params = Promise<{ locale: Locale; slug: string; productId: string }>;

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { productId, locale } = await params;
  const product = await getProduct(productId);
  const t = await getTranslations({ locale, namespace: "shop" });
  const canonical = productHref(product.merchant, product.id);
  const description = product.description ?? t("productAt", { merchant: product.merchant.name });
  const title = `${product.name} · ${product.merchant.name}`;
  return {
    title,
    description,
    alternates: { canonical },
    openGraph: {
      type: "website",
      title,
      description,
      url: canonical,
      images: product.image_urls.map((url) => ({ url, alt: product.name })),
    },
    twitter: {
      card: product.image_urls.length > 0 ? "summary_large_image" : "summary",
      title,
      description,
      images: product.image_urls.slice(0, 1),
    },
  };
}

export default async function ProductPage({ params }: { params: Params }) {
  const { slug, productId } = await params;
  const t = await getTranslations("shop");
  const product = await getProduct(productId);
  const { merchant } = product;
  // A link with another merchant's slug (or the id) goes to the one canonical URL.
  if (decodeURIComponent(slug) !== (merchant.slug ?? merchant.id)) {
    permanentRedirect(productHref(merchant, product.id));
  }

  return (
    <>
      <SiteHeader />
      <OfflineBanner />
      <main className="mx-auto grid w-full max-w-5xl gap-6 px-4 py-6 md:grid-cols-2">
        <Thumb
          src={product.image_urls[0]}
          alt={product.name}
          priority
          iconKey={product.icon_key}
          iconSize={200}
          className="aspect-square w-full rounded-card"
        />
        <div className="flex flex-col gap-4">
          <nav className="text-body-sm">
            <Link href={merchantHref(merchant)} className="text-action underline-offset-4 hover:underline">
              {merchant.name}
            </Link>
          </nav>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="font-display text-h1">{product.name}</h1>
            <OpenBadge open={merchant.is_open_now} />
          </div>
          <Price santim={product.price_santim} className="font-display text-title" />
          {product.description ? <p className="text-body-sm text-text-secondary">{product.description}</p> : null}
          {product.requires_prescription ? (
            <Notice tone="warning">{t("prescriptionNotice")}</Notice>
          ) : null}
          <AddToCartForm
            product={product}
            merchant={{ id: merchant.id, slug: merchant.slug, name: merchant.name, isOpenNow: merchant.is_open_now }}
          />
        </div>
      </main>
      <SiteFooter />
    </>
  );
}
