"use client";

import { unwrap } from "@adamago/api-client";

import type { PickerOption } from "@/components/entity-picker";

import { api } from "./api";

const PICKER_PAGE_SIZE = 10;

/** Merchants whose name matches (any status). */
export async function searchMerchants(text: string): Promise<PickerOption[]> {
  const page = await unwrap(
    api.GET("/api/v1/admin/merchants", { params: { query: { q: text, page_size: PICKER_PAGE_SIZE } } }),
  );
  return page.items.map((m) => ({ id: m.id, label: m.name, detail: m.phone ?? undefined }));
}

export async function merchantName(id: string): Promise<string> {
  const merchant = await unwrap(api.GET("/api/v1/admin/merchants/{merchant_id}", { params: { path: { merchant_id: id } } }));
  return merchant.name;
}

/** Couriers whose name or phone matches (any status). */
export async function searchCouriers(text: string): Promise<PickerOption[]> {
  const page = await unwrap(
    api.GET("/api/v1/admin/couriers", { params: { query: { q: text, page_size: PICKER_PAGE_SIZE } } }),
  );
  return page.items.map((c) => ({ id: c.id, label: c.full_name, detail: c.phone ?? undefined }));
}

export async function courierName(id: string): Promise<string> {
  const courier = await unwrap(api.GET("/api/v1/admin/couriers/{courier_id}", { params: { path: { courier_id: id } } }));
  return courier.full_name;
}

/** Active admins (complaint assignees). */
export async function searchAdmins(text: string): Promise<PickerOption[]> {
  const page = await unwrap(
    api.GET("/api/v1/admin/admins", { params: { query: { q: text, status: "active", page_size: PICKER_PAGE_SIZE } } }),
  );
  return page.items.map((a) => ({ id: a.id, label: a.full_name ?? a.email ?? a.id, detail: a.email ?? undefined }));
}

export async function adminName(id: string): Promise<string> {
  const admin = await unwrap(api.GET("/api/v1/admin/admins/{admin_id}", { params: { path: { admin_id: id } } }));
  return admin.full_name ?? admin.email ?? id;
}
