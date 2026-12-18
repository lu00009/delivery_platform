"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";

import { api } from "@/lib/api";

export type Product = Schemas["ProductOut"];
export type Section = Schemas["SectionOut"];
export type OptionGroup = Schemas["OptionGroupOut"];

export const menuKeys = {
  all: (merchantId: string) => ["menu", merchantId] as const,
  sections: (merchantId: string) => ["menu", merchantId, "sections"] as const,
  products: (merchantId: string, sectionId: string | null) => ["menu", merchantId, "products", sectionId] as const,
  product: (merchantId: string, productId: string) => ["menu", merchantId, "product", productId] as const,
  categories: (category: string) => ["categories", category] as const,
};

const PAGE_SIZE = 50;

export function useSections(merchantId: string) {
  return useQuery({
    queryKey: menuKeys.sections(merchantId),
    queryFn: () =>
      unwrap(api.GET("/api/v1/merchants/{merchant_id}/sections", { params: { path: { merchant_id: merchantId } } })),
  });
}

/** Every product (inactive and sold out too), 50 at a time. */
export function useProducts(merchantId: string, sectionId: string | null) {
  return useInfiniteQuery({
    queryKey: menuKeys.products(merchantId, sectionId),
    initialPageParam: 1,
    queryFn: ({ pageParam }) =>
      unwrap(
        api.GET("/api/v1/merchants/{merchant_id}/catalog/products", {
          params: {
            path: { merchant_id: merchantId },
            query: { page: pageParam, page_size: PAGE_SIZE, ...(sectionId ? { section_id: sectionId } : {}) },
          },
        }),
      ),
    getNextPageParam: (last) => (last.has_next ? last.page + 1 : undefined),
  });
}

export function useProduct(merchantId: string, productId: string) {
  return useQuery({
    queryKey: menuKeys.product(merchantId, productId),
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/merchants/{merchant_id}/products/{product_id}", {
          params: { path: { merchant_id: merchantId, product_id: productId } },
        }),
      ),
  });
}

export interface CategoryChoice {
  id: string;
  slug: string;
  label: string;
}

/** Active platform categories for this kind of merchant, flattened as "Parent › Child". */
export function useCategoryChoices(category: Schemas["MerchantCategory"], locale: string) {
  return useQuery({
    queryKey: menuKeys.categories(category),
    queryFn: () => unwrap(api.GET("/api/v1/categories", { params: { query: { merchant_category: category } } })),
    staleTime: 10 * 60_000,
    select: (tree): CategoryChoice[] => {
      const name = (node: Schemas["CategoryTreeOut"]) =>
        locale === "am" ? node.name_am : locale === "om" ? node.name_om : node.name_en;
      const out: CategoryChoice[] = [];
      const walk = (nodes: Schemas["CategoryTreeOut"][], prefix: string) => {
        for (const node of nodes) {
          const label = prefix ? `${prefix} › ${name(node)}` : name(node);
          out.push({ id: node.id, slug: node.slug, label });
          walk(node.children, label);
        }
      };
      walk(tree.items, "");
      return out;
    },
  });
}
