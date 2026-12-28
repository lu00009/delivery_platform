"use client";

import { EmptyState } from "@adamago/ui/components/states";
import { Table, TableCard, TableHead, Td, Th, Tr } from "@adamago/ui/components/table";
import { unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Input } from "@adamago/ui/components/input";
import { Thumb } from "@adamago/ui/components/thumb";
import { toast } from "@adamago/ui/components/toaster";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { FileUp, Plus } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { PageHeader } from "@adamago/ui/components/page-header";
import { ListSkeleton, QueryError } from "@/components/query-state";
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
    <div className="flex flex-col gap-5">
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
      <div className="flex flex-col gap-5 lg:flex-row lg:items-start">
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
            <div className="sticky top-16 z-10 flex flex-wrap items-center gap-3 rounded-card border border-action bg-primary-soft px-4 py-2 text-on-primary-soft">
              <span className="flex-1 text-body-sm font-medium">{t("selected", { count: selected.size })}</span>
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
            <TableCard>
              <Table caption={t("title")}>
                <TableHead>
                  <tr>
                    <Th className="w-10">
                      <input
                        type="checkbox"
                        aria-label={t("selectAll")}
                        checked={allSelected}
                        onChange={() => {
                          setSelected(allSelected ? new Set() : new Set(items.map((p) => p.id)));
                        }}
                      />
                    </Th>
                    <Th>{t("product")}</Th>
                    <Th numeric>{t("price")}</Th>
                    <Th>{t("stock")}</Th>
                    <Th>{t("available")}</Th>
                  </tr>
                </TableHead>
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
              </Table>
            </TableCard>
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
    <Tr className={selected ? "bg-primary-soft hover:bg-primary-soft" : undefined}>
      <Td>
        <input type="checkbox" aria-label={t("selectProduct", { name: product.name })} checked={selected} onChange={onSelect} />
      </Td>
      <Td>
        <Link href={`/menu/products/${product.id}`} className="flex min-w-44 items-center gap-3 hover:underline">
          <Thumb src={product.thumbnail_url} alt="" iconKey={product.icon_key} iconSize={24} className="size-10 shrink-0 rounded-input" />
          <span className="flex flex-col">
            <span className="font-medium">{product.name}</span>
            <span className="text-caption font-normal text-text-secondary">
              {!product.is_active ? t("hidden") : soldOut ? t("soldOut") : t("onSale")}
              {product.option_groups.length > 0 ? ` · ${t("optionGroups", { count: product.option_groups.length })}` : ""}
            </span>
          </span>
        </Link>
      </Td>
      <Td numeric>{format.money(product.price_santim)}</Td>
      <Td>
        <Input
          aria-label={t("stockOf", { name: product.name })}
          inputMode="numeric"
          placeholder={t("notTracked")}
          className="min-h-control-sm w-28"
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
      </Td>
      <Td>
        <Switch
          checked={product.is_available}
          disabled={availability.isPending}
          label={t("availableOf", { name: product.name })}
          onChange={(isAvailable) => {
            availability.mutate({ is_available: isAvailable });
          }}
        />
      </Td>
    </Tr>
  );
}
