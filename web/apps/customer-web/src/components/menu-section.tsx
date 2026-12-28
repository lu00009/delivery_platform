"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Skeleton } from "@adamago/ui/components/skeleton";
import { useInfiniteQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";

import { browserApi } from "@/lib/browser-api";

import { type MerchantRef, ProductRow } from "./add-to-cart";
import { productHref } from "./cards";
import { LoadError } from "./states";

/**
 * One menu section. The server renders the first section's first page; the
 * rest load here, a page at a time (the API paginates large menus).
 */
export function MenuSection({
  section,
  merchant,
}: {
  section: Schemas["PublicSectionOut"];
  merchant: MerchantRef;
}) {
  const t = useTranslations("shop");
  const rendered = section.products.length > 0;
  const query = useInfiniteQuery({
    queryKey: ["menu", merchant.id, section.id],
    initialPageParam: rendered ? section.next_cursor : null,
    queryFn: ({ pageParam }) =>
      unwrap(
        browserApi.GET("/api/v1/merchants/{id_or_slug}/products", {
          params: {
            path: { id_or_slug: merchant.id },
            query: { section_id: section.id, limit: 20, ...(pageParam ? { cursor: pageParam } : {}) },
          },
        }),
      ),
    getNextPageParam: (last) => last.next_cursor,
    // The first section's first page came with the page: load more only on demand.
    enabled: !rendered,
  });

  const products = [...section.products, ...(query.data?.pages.flatMap((p) => p.items) ?? [])];
  const hasMore = rendered && !query.data ? section.next_cursor !== null : query.hasNextPage;

  return (
    <section aria-labelledby={`section-${section.id}`} className="flex flex-col gap-3">
      <h2 id={`section-${section.id}`} className="font-display text-title">
        {section.name} <span className="text-body-sm text-text-secondary">({section.product_count})</span>
      </h2>
      {query.isError && products.length === 0 ? (
        <LoadError error={query.error} onRetry={() => void query.refetch()} />
      ) : (
        <ul className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {products.map((product) => (
            <ProductRow key={product.id} product={product} merchant={merchant} href={productHref(merchant, product.id)} />
          ))}
          {query.isPending && !rendered
            ? Array.from({ length: Math.min(4, section.product_count) }, (_, i) => (
                <li key={i}>
                  <Skeleton className="h-28 w-full rounded-card" />
                </li>
              ))
            : null}
        </ul>
      )}
      {hasMore ? (
        <Button
          variant="secondary"
          disabled={query.isFetching}
          onClick={() => {
            // With no page loaded yet, this fetches initialPageParam: the server page's next_cursor.
            void query.fetchNextPage();
          }}
        >
          {t("showMore")}
        </Button>
      ) : null}
    </section>
  );
}
