"use client";

import { unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Input } from "@adamago/ui/components/input";
import { toast } from "@adamago/ui/components/toaster";
import { cn } from "@adamago/ui/lib/cn";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { FileUp, ImageOff, Plus } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { PageHeader } from "@/components/page-header";
import { EmptyState, ListSkeleton, QueryError } from "@/components/query-state";
import { Switch } from "@/components/switch";
import { api } from "@/lib/api";
import { useErrorToast } from "@/lib/errors";
import { useFormat } from "@/lib/format";
import { useMerchant } from "@/lib/merchant";

import { menuKeys, type Product, useProducts, useSections } from "./queries";
import { SectionsPanel } from "./sections-panel";

/**
 * The menu: sections, and their products with availability and stock that
 * change at once. Select several products to switch them on or off together.
 */
export function MenuPage() {
  const t = useTranslations("menu");
  const { merchantId } = useMerchant();
  const [sectionId, setSectionId] = useState<string | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const sections = useSections(merchantId);
  const products = useProducts(merchantId, sectionId);
  const client = useQueryClient();
  const showError = useErrorToast();
  const items = products.data?.pages.flatMap((page) => page.items) ?? [];

  const bulk = useMutation({
    mutationFn: (isAvailable: boolean) =>
      unwrap(
        api.POST("/api/v1/merchants/{merchant_id}/products/availability", {
          params: { path: { merchant_id: merchantId } },
          body: { product_ids: [...selected], is_available: isAvailable },
        }),
      ),
    meta: { silent: true },
    onError: showError,
    onSuccess: async (out) => {
      toast.success(t(out.is_available ? "bulkAvailableDone" : "bulkSoldOutDone", { count: out.product_ids.length }));
      setSelected(new Set());
      await client.invalidateQueries({ queryKey: menuKeys.all(merchantId) });
    },
  });

  const toggle = (id: string) => {
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };
  const allSelected = items.length > 0 && items.every((p) => selected.has(p.id));
  const noSections = sections.isSuccess && sections.data.items.length === 0;

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t("title")}
        description={t("subtitle")}
        actions={
          <>
            <Button asChild variant="secondary">
              <Link href="/menu/import">
                <FileUp aria-hidden />
                {t("import")}
              </Link>
            </Button>
            {noSections ? null : (
              <Button asChild>
                <Link href={sectionId ? `/menu/products/new?section=${sectionId}` : "/menu/products/new"}>
                  <Plus aria-hidden />
                  {t("addProduct")}
                </Link>
              </Button>
            )}
          </>
        }
      />
      <div className="flex flex-col gap-6 lg:flex-row">
        <SectionsPanel
          merchantId={merchantId}
          query={sections}
          selected={sectionId}
          onSelect={(id) => {
            setSectionId(id);
            setSelected(new Set());
          }}
        />
        <div className="flex min-w-0 flex-1 flex-col gap-3">
          {selected.size > 0 ? (
            <div className="sticky top-2 z-10 flex flex-wrap items-center gap-3 rounded-card border border-action bg-primary-soft text-on-primary-soft px-4 py-3">
              <span className="flex-1 text-body-sm font-semibold">{t("selected", { count: selected.size })}</span>
              <Button size="sm" variant="secondary" disabled={bulk.isPending} onClick={() => { bulk.mutate(true); }}>
                {t("markAvailable")}
              </Button>
              <Button size="sm" variant="secondary" disabled={bulk.isPending} onClick={() => { bulk.mutate(false); }}>
                {t("markSoldOut")}
              </Button>
              <Button size="sm" variant="ghost" onClick={() => { setSelected(new Set()); }}>
                {t("clearSelection")}
              </Button>
            </div>
          ) : null}
          {products.isPending ? <ListSkeleton /> : null}
          {products.isError ? <QueryError error={products.error} onRetry={() => { void products.refetch(); }} /> : null}
          {products.isSuccess && items.length === 0 ? (
            <EmptyState
              title={noSections ? t("noSectionsTitle") : t("emptyTitle")}
              body={noSections ? t("noSectionsBody") : t("emptyBody")}
            />
          ) : null}
          {items.length > 0 ? (
            <div className="overflow-x-auto rounded-card border border-border bg-surface shadow-card">
              <table className="w-full text-left text-body-sm">
                <thead className="border-b border-border text-caption text-text-secondary">
                  <tr>
                    <th scope="col" className="w-10 px-3 py-2">
                      <input
                        type="checkbox"
                        aria-label={t("selectAll")}
                        checked={allSelected}
                        onChange={() => {
                          setSelected(allSelected ? new Set() : new Set(items.map((p) => p.id)));
                        }}
                      />
                    </th>
                    <th scope="col" className="px-3 py-2">{t("product")}</th>
                    <th scope="col" className="px-3 py-2">{t("price")}</th>
                    <th scope="col" className="px-3 py-2">{t("stock")}</th>
                    <th scope="col" className="px-3 py-2">{t("available")}</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((product) => (
                    <ProductRow
                      key={`${product.id}-${product.updated_at}`}
                      product={product}
                      merchantId={merchantId}
                      selected={selected.has(product.id)}
                      onSelect={() => {
                        toggle(product.id);
                      }}
                    />
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
          {products.hasNextPage ? (
            <Button
              variant="secondary"
              className="self-center"
              disabled={products.isFetchingNextPage}
              onClick={() => {
                void products.fetchNextPage();
              }}
            >
              {t("loadMore")}
            </Button>
          ) : null}
        </div>
      </div>
    </div>
  );
}

function ProductRow({
  product,
  merchantId,
  selected,
  onSelect,
}: {
  product: Product;
  merchantId: string;
  selected: boolean;
  onSelect: () => void;
}) {
  const t = useTranslations("menu");
  const format = useFormat();
  const client = useQueryClient();
  const showError = useErrorToast();
  const [stock, setStock] = useState(product.stock_qty === null ? "" : String(product.stock_qty));
  const [stockError, setStockError] = useState(false);
  const availability = useMutation({
    mutationFn: (body: { is_available?: boolean; stock_qty?: number | null }) =>
      unwrap(
        api.PATCH("/api/v1/merchants/{merchant_id}/products/{product_id}/availability", {
          params: { path: { merchant_id: merchantId, product_id: product.id } },
          body,
        }),
      ),
    meta: { silent: true },
    onError: showError,
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: menuKeys.all(merchantId) });
    },
  });

  function saveStock() {
    const text = stock.trim();
    const current = product.stock_qty === null ? "" : String(product.stock_qty);
    if (text === current) return;
    if (text !== "" && !/^\d{1,7}$/.test(text)) {
      setStockError(true);
      return;
    }
    setStockError(false);
    availability.mutate({ stock_qty: text === "" ? null : Number.parseInt(text, 10) });
  }

  const soldOut = !product.is_available || product.stock_qty === 0;
  return (
    <tr className={cn("border-b border-border last:border-0", selected && "bg-primary-soft")}>
      <td className="px-3 py-2">
        <input type="checkbox" aria-label={t("selectProduct", { name: product.name })} checked={selected} onChange={onSelect} />
      </td>
      <td className="px-3 py-2">
        <Link href={`/menu/products/${product.id}`} className="flex items-center gap-3 hover:underline">
          {product.image_urls[0] ? (
            // Product images come from the storage host (CSP img-src).
            // eslint-disable-next-line @next/next/no-img-element
            <img src={product.image_urls[0]} alt="" className="size-10 rounded-input object-cover" />
          ) : (
            <span className="flex size-10 items-center justify-center rounded-input bg-surface-2">
              <ImageOff aria-hidden className="size-4 text-text-secondary" />
            </span>
          )}
          <span className="flex flex-col">
            <span className="font-semibold">{product.name}</span>
            <span className="text-caption text-text-secondary">
              {!product.is_active ? t("hidden") : soldOut ? t("soldOut") : t("onSale")}
              {product.option_groups.length > 0 ? ` · ${t("optionGroups", { count: product.option_groups.length })}` : ""}
            </span>
          </span>
        </Link>
      </td>
      <td className="whitespace-nowrap px-3 py-2">{format.money(product.price_santim)}</td>
      <td className="px-3 py-2">
        <Input
          aria-label={t("stockOf", { name: product.name })}
          inputMode="numeric"
          placeholder={t("notTracked")}
          className="min-h-10 w-28"
          value={stock}
          aria-invalid={stockError || undefined}
          onChange={(event) => {
            setStock(event.target.value);
          }}
          onBlur={saveStock}
          onKeyDown={(event) => {
            if (event.key === "Enter") saveStock();
          }}
        />
      </td>
      <td className="px-3 py-2">
        <Switch
          checked={product.is_available}
          disabled={availability.isPending}
          label={t("availableOf", { name: product.name })}
          onChange={(isAvailable) => {
            availability.mutate({ is_available: isAvailable });
          }}
        />
      </td>
    </tr>
  );
}
