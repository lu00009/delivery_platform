import "server-only";

import { ApiError, type Schemas, unwrap } from "@adamago/api-client";
import { notFound } from "next/navigation";
import { cache } from "react";

import { publicApi } from "./public-api";

async function orNotFound<T>(request: Promise<T>): Promise<T> {
  try {
    return await request;
  } catch (error) {
    if (error instanceof ApiError && (error.status === 404 || error.status === 422)) notFound();
    throw error;
  }
}

/** One request per render, shared by generateMetadata and the page. */
export const getMerchant = cache(
  (idOrSlug: string): Promise<Schemas["MerchantDetailOut"]> =>
    orNotFound(
      unwrap(publicApi.GET("/api/v1/merchants/{id_or_slug}", { params: { path: { id_or_slug: idOrSlug } } })),
    ),
);

export const getProduct = cache(
  (productId: string): Promise<Schemas["ProductDetailOut"]> =>
    orNotFound(
      unwrap(publicApi.GET("/api/v1/products/{product_id}", { params: { path: { product_id: productId } } })),
    ),
);
