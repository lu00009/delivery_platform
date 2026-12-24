"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Skeleton } from "@adamago/ui/components/skeleton";
import { toast } from "@adamago/ui/components/toaster";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp } from "lucide-react";
import { useTranslations } from "next-intl";

import { ActionDialog } from "@/components/action-dialog";
import { PageHeader } from "@/components/page-header";
import { QueryError } from "@/components/query-state";
import { UrlTabs, useUrlTab } from "@/components/url-tabs";
import { api } from "@/lib/api";

import { CategoryDialog } from "./category-dialog";
import { MerchantTypeSwitch } from "./merchant-type-switch";

type Category = Schemas["CategoryAdminOut"];
type MerchantCategory = Schemas["MerchantCategory"];

const MERCHANT_CATEGORIES = ["food", "grocery_shop", "pharmacy"] as const;
const PAGE_SIZE = 50;
/** 50 × 40 = 2000 categories: far more than a marketplace's tree. */
const MAX_PAGES = 40;

/** Every category of one merchant category (the API pages at 50). */
async function fetchAll(merchantCategory: MerchantCategory): Promise<Category[]> {
  const all: Category[] = [];
  for (let page = 1; page <= MAX_PAGES; page += 1) {
    const result = await unwrap(
      api.GET("/api/v1/admin/categories", {
        params: { query: { merchant_category: merchantCategory, page, page_size: PAGE_SIZE } },
      }),
    );
    all.push(...result.items);
    if (!result.has_next) break;
  }
  return all;
}

function byOrder(a: Category, b: Category): number {
  return a.sort_order - b.sort_order || a.name_en.localeCompare(b.name_en);
}

/** Children of each parent (null: top level), in display order. */
function childrenOf(categories: Category[]): Map<string | null, Category[]> {
  const tree = new Map<string | null, Category[]>();
  const ids = new Set(categories.map((c) => c.id));
  for (const category of categories) {
    // A parent outside the list would hide the child: show it at the top instead.
    const parent = category.parent_id && ids.has(category.parent_id) ? category.parent_id : null;
    tree.set(parent, [...(tree.get(parent) ?? []), category]);
  }
  for (const list of tree.values()) list.sort(byOrder);
  return tree;
}

export function CategoriesTree() {
  const t = useTranslations("categories");
  const tMerchant = useTranslations("merchantCategory");
  const merchantCategory = useUrlTab(MERCHANT_CATEGORIES);
  const queryKey = ["admin", "categories", merchantCategory];
  const client = useQueryClient();
  const query = useQuery({ queryKey, queryFn: () => fetchAll(merchantCategory) });

  const invalidate = () => client.invalidateQueries({ queryKey: ["admin", "categories"] });
  const reorder = useMutation({
    mutationFn: (body: Schemas["CategoryReorderIn"]) => unwrap(api.POST("/api/v1/admin/categories/reorder", { body })),
    onSuccess: invalidate,
    onError: () => void invalidate(),
  });
  const toggle = useMutation({
    mutationFn: (category: Category) =>
      unwrap(
        api.PATCH("/api/v1/admin/categories/{category_id}", {
          params: { path: { category_id: category.id } },
          body: { is_active: !category.is_active },
        }),
      ),
    onSuccess: async (saved) => {
      toast.success(saved.is_active ? t("activated", { name: saved.name_en }) : t("deactivated", { name: saved.name_en }));
      await invalidate();
    },
  });
  const remove = useMutation({
    mutationFn: (category: Category) =>
      unwrap(api.DELETE("/api/v1/admin/categories/{category_id}", { params: { path: { category_id: category.id } } })),
    onSuccess: async () => {
      toast.success(t("deleted"));
      await invalidate();
    },
  });

  const tree = query.data ? childrenOf(query.data) : new Map<string | null, Category[]>();
  const all = query.data ?? [];

  function move(siblings: Category[], index: number, by: -1 | 1) {
    const target = index + by;
    const moved = siblings[index];
    const other = siblings[target];
    if (!moved || !other) return;
    const ordered = siblings.map((c) => c.id);
    ordered[index] = other.id;
    ordered[target] = moved.id;
    reorder.mutate({ merchant_category: merchantCategory, parent_id: moved.parent_id, ordered_ids: ordered });
  }

  function renderLevel(parent: string | null, depth: number) {
    const siblings = tree.get(parent) ?? [];
    if (siblings.length === 0) return null;
    return (
      <ul className={depth > 0 ? "ml-6 border-l border-border pl-3" : "flex flex-col"}>
        {siblings.map((category, index) => (
          <li key={category.id} className="flex flex-col">
            <div className="flex flex-wrap items-center gap-3 border-b border-border py-2">
              <div className="flex gap-1">
                <Button
                  size="icon"
                  variant="ghost"
                  className="size-8"
                  aria-label={t("moveUp", { name: category.name_en })}
                  disabled={index === 0 || reorder.isPending}
                  onClick={() => {
                    move(siblings, index, -1);
                  }}
                >
                  <ArrowUp aria-hidden />
                </Button>
                <Button
                  size="icon"
                  variant="ghost"
                  className="size-8"
                  aria-label={t("moveDown", { name: category.name_en })}
                  disabled={index === siblings.length - 1 || reorder.isPending}
                  onClick={() => {
                    move(siblings, index, 1);
                  }}
                >
                  <ArrowDown aria-hidden />
                </Button>
              </div>
              <div className="flex min-w-48 flex-1 flex-col">
                <span className={category.is_active ? "font-semibold" : "font-semibold text-text-secondary line-through"}>
                  {category.name_en}
                </span>
                <span className="text-caption text-text-secondary">
                  <span lang="am">{category.name_am}</span> · <span lang="om">{category.name_om}</span> · {category.slug}
                </span>
              </div>
              <label className="flex items-center gap-2 text-body-sm">
                <input
                  type="checkbox"
                  className="size-5"
                  checked={category.is_active}
                  disabled={toggle.isPending}
                  onChange={() => {
                    toggle.mutate(category);
                  }}
                />
                {t("active")}
              </label>
              <CategoryDialog
                merchantCategory={merchantCategory}
                categories={all}
                category={category}
                triggerLabel={t("edit")}
              />
              <CategoryDialog
                merchantCategory={merchantCategory}
                categories={all}
                parentId={category.id}
                triggerLabel={t("addChild")}
              />
              <ActionDialog
                title={t("deleteTitle", { name: category.name_en })}
                description={t("deleteBody")}
                confirmLabel={t("delete")}
                destructive
                pending={remove.isPending}
                onConfirm={() => remove.mutateAsync(category)}
                trigger={(open) => (
                  <Button size="sm" variant="ghost" onClick={open}>
                    {t("delete")}
                  </Button>
                )}
              />
            </div>
            {renderLevel(category.id, depth + 1)}
          </li>
        ))}
      </ul>
    );
  }

  return (
    <>
      <PageHeader
        title={t("title")}
        description={t("subtitle")}
        actions={
          <CategoryDialog merchantCategory={merchantCategory} categories={all} parentId={null} triggerLabel={t("new")} primary />
        }
      />
      <UrlTabs tabs={MERCHANT_CATEGORIES} label={t("tabs")} tabLabel={(value) => tMerchant(value)} />
      <MerchantTypeSwitch merchantCategory={merchantCategory} />
      {query.isPending ? (
        <div role="status" className="flex flex-col gap-2">
          <span className="sr-only">{t("loading")}</span>
          <Skeleton className="h-12" />
          <Skeleton className="h-12" />
          <Skeleton className="h-12" />
        </div>
      ) : query.isError ? (
        <QueryError error={query.error} onRetry={() => void query.refetch()} />
      ) : all.length === 0 ? (
        <p className="rounded-card border border-border bg-surface shadow-card p-6 text-body-sm text-text-secondary">{t("empty")}</p>
      ) : (
        <div className="rounded-card border border-border bg-surface shadow-card px-4">{renderLevel(null, 0)}</div>
      )}
    </>
  );
}
