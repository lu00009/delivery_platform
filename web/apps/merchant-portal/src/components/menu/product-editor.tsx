"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Input } from "@adamago/ui/components/input";
import { toast } from "@adamago/ui/components/toaster";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, Trash2, X } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { type SubmitEvent, useId, useState } from "react";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { Field, selectClass, textareaClass } from "@/components/field";
import { PageHeader } from "@/components/page-header";
import { DetailSkeleton, QueryError } from "@/components/query-state";
import { Section } from "@/components/section";
import { Switch } from "@/components/switch";
import { UploadButton } from "@/components/upload-button";
import { api } from "@/lib/api";
import { useErrorToast } from "@/lib/errors";
import { useMerchant } from "@/lib/merchant";
import { parseEtb, santimToInput } from "@/lib/money";

import { OptionGroupsEditor } from "./option-groups-editor";
import { menuKeys, type Product, useCategoryChoices, useProduct, useSections } from "./queries";

const MAX_IMAGES = 5;

interface Image {
  key: string;
  url: string | null;
}

/** /menu/products/[id]: load the product, then edit it. */
export function EditProduct({ productId }: { productId: string }) {
  const { merchantId } = useMerchant();
  const query = useProduct(merchantId, productId);
  if (query.isPending) return <DetailSkeleton />;
  if (query.isError) {
    return (
      <QueryError
        error={query.error}
        onRetry={() => {
          void query.refetch();
        }}
      />
    );
  }
  return <ProductForm key={query.data.updated_at} product={query.data} />;
}

/** /menu/products/new */
export function NewProduct() {
  const params = useSearchParams();
  return <ProductForm product={null} initialSection={params.get("section")} />;
}

function ProductForm({ product, initialSection = null }: { product: Product | null; initialSection?: string | null }) {
  const t = useTranslations("product");
  const tc = useTranslations("common");
  const id = useId();
  const router = useRouter();
  const locale = useLocale();
  const client = useQueryClient();
  const showError = useErrorToast();
  const { merchant, merchantId } = useMerchant();
  const sections = useSections(merchantId);
  const categories = useCategoryChoices(merchant.category, locale);
  const [form, setForm] = useState({
    sectionId: product?.section_id ?? initialSection ?? "",
    name: product?.name ?? "",
    description: product?.description ?? "",
    price: product ? santimToInput(product.price_santim) : "",
    categoryId: product?.platform_category_id ?? "",
    trackStock: product ? product.stock_qty !== null : false,
    stock: product?.stock_qty === null || product === null ? "" : String(product.stock_qty),
    available: product?.is_available ?? true,
    active: product?.is_active ?? true,
    prescription: product?.requires_prescription ?? false,
    sortOrder: String(product?.sort_order ?? 0),
  });
  const [images, setImages] = useState<Image[]>(
    product ? product.image_keys.map((key, i) => ({ key, url: product.image_urls[i] ?? null })) : [],
  );
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [confirmDelete, setConfirmDelete] = useState(false);

  const save = useMutation({
    mutationFn: (body: Schemas["ProductCreateIn"]) =>
      product
        ? unwrap(
            api.PATCH("/api/v1/merchants/{merchant_id}/products/{product_id}", {
              params: { path: { merchant_id: merchantId, product_id: product.id } },
              body,
            }),
          )
        : unwrap(
            api.POST("/api/v1/merchants/{merchant_id}/products", { params: { path: { merchant_id: merchantId } }, body }),
          ),
    meta: { silent: true },
    onError: showError,
    onSuccess: async (saved) => {
      toast.success(product ? t("saved") : t("created"));
      client.setQueryData(menuKeys.product(merchantId, saved.id), saved);
      await client.invalidateQueries({ queryKey: menuKeys.all(merchantId) });
      // A new product continues on its page, where option groups can be added.
      if (!product) router.replace(`/menu/products/${saved.id}`);
    },
  });
  const remove = useMutation({
    mutationFn: () => {
      if (!product) throw new Error("nothing to delete");
      return unwrap(
        api.DELETE("/api/v1/merchants/{merchant_id}/products/{product_id}", {
          params: { path: { merchant_id: merchantId, product_id: product.id } },
        }),
      );
    },
    meta: { silent: true },
    onError: showError,
    onSuccess: async () => {
      toast.success(t("deleted"));
      await client.invalidateQueries({ queryKey: menuKeys.all(merchantId) });
      router.replace("/menu");
    },
  });

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const found: Record<string, string> = {};
    if (!form.sectionId) found.section = t("sectionRequired");
    if (!form.name.trim()) found.name = t("nameRequired");
    const price = parseEtb(form.price);
    if (price === null || price <= 0 || price > 100_000_000) found.price = t("priceInvalid");
    const stock = form.trackStock ? Number.parseInt(form.stock, 10) : null;
    if (form.trackStock && (!/^\d{1,7}$/.test(form.stock.trim()) || (stock ?? 0) > 1_000_000)) found.stock = t("stockInvalid");
    if (!/^\d{1,6}$/.test(form.sortOrder.trim()) || Number(form.sortOrder) > 100_000) found.sortOrder = t("sortOrderInvalid");
    setErrors(found);
    if (Object.keys(found).length > 0 || price === null) return;
    save.mutate({
      section_id: form.sectionId,
      name: form.name.trim(),
      description: form.description.trim() || null,
      price_santim: price,
      platform_category_id: form.categoryId || null,
      image_keys: images.map((image) => image.key),
      stock_qty: stock,
      is_available: form.available,
      is_active: form.active,
      requires_prescription: merchant.category === "pharmacy" ? form.prescription : false,
      sort_order: Number.parseInt(form.sortOrder, 10),
    });
  }

  const set = (name: keyof typeof form) => (event: { target: { value: string } }) => {
    setForm({ ...form, [name]: event.target.value });
  };
  const move = (index: number, by: number) => {
    const next = [...images];
    const [image] = next.splice(index, 1);
    if (image) next.splice(index + by, 0, image);
    setImages(next);
  };

  return (
    <div className="flex flex-col gap-6">
      <Link href="/menu" className="flex items-center gap-1 text-body-sm text-text-secondary hover:underline">
        <ArrowLeft aria-hidden className="size-4" />
        {t("back")}
      </Link>
      <PageHeader
        title={product ? product.name : t("newTitle")}
        actions={
          product ? (
            <Button variant="ghost" onClick={() => { setConfirmDelete(true); }}>
              <Trash2 aria-hidden />
              {tc("delete")}
            </Button>
          ) : null
        }
      />
      <form noValidate onSubmit={submit} className="flex flex-col gap-6">
        <Section title={t("details")}>
          <Field id={`${id}-section`} label={t("section")} error={errors.section}>
            <select id={`${id}-section`} className={selectClass} value={form.sectionId} onChange={set("sectionId")} aria-invalid={errors.section ? true : undefined}>
              <option value="">{t("chooseSection")}</option>
              {sections.data?.items.map((section) => (
                <option key={section.id} value={section.id}>
                  {section.name}
                </option>
              ))}
            </select>
          </Field>
          <Field id={`${id}-name`} label={t("name")} error={errors.name}>
            <Input id={`${id}-name`} maxLength={150} value={form.name} onChange={set("name")} aria-invalid={errors.name ? true : undefined} />
          </Field>
          <Field id={`${id}-description`} label={t("description")}>
            <textarea id={`${id}-description`} maxLength={1000} className={textareaClass} value={form.description} onChange={set("description")} />
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field id={`${id}-price`} label={t("price")} hint={t("priceHint")} error={errors.price}>
              <Input id={`${id}-price`} inputMode="decimal" placeholder="250.00" value={form.price} onChange={set("price")} aria-invalid={errors.price ? true : undefined} />
            </Field>
            <Field id={`${id}-category`} label={t("category")} hint={t("categoryHint")}>
              <select id={`${id}-category`} className={selectClass} value={form.categoryId} onChange={set("categoryId")}>
                <option value="">{t("noCategory")}</option>
                {categories.data?.map((category) => (
                  <option key={category.id} value={category.id}>
                    {category.label}
                  </option>
                ))}
              </select>
            </Field>
          </div>
          <Field id={`${id}-order`} label={t("sortOrder")} hint={t("sortOrderHint")} error={errors.sortOrder}>
            <Input id={`${id}-order`} inputMode="numeric" className="w-32" value={form.sortOrder} onChange={set("sortOrder")} />
          </Field>
        </Section>

        <Section title={t("images")} description={t("imagesHint", { max: MAX_IMAGES })}>
          {images.length > 0 ? (
            <ul className="flex flex-wrap gap-3">
              {images.map((image, index) => (
                <li key={image.key} className="flex flex-col items-center gap-1">
                  {image.url ? (
                    // Product images from the storage host (CSP img-src).
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={image.url} alt={t("imageN", { n: index + 1 })} className="size-24 rounded-input border border-border object-cover" />
                  ) : (
                    <span className="size-24 rounded-input bg-surface-2" />
                  )}
                  <span className="flex">
                    <Button type="button" size="sm" variant="ghost" aria-label={t("moveLeft")} disabled={index === 0} onClick={() => { move(index, -1); }}>
                      <ArrowLeft aria-hidden />
                    </Button>
                    <Button type="button" size="sm" variant="ghost" aria-label={t("removeImage")} onClick={() => { setImages(images.filter((_, i) => i !== index)); }}>
                      <X aria-hidden />
                    </Button>
                    <Button type="button" size="sm" variant="ghost" aria-label={t("moveRight")} disabled={index === images.length - 1} onClick={() => { move(index, 1); }}>
                      <ArrowRight aria-hidden />
                    </Button>
                  </span>
                </li>
              ))}
            </ul>
          ) : null}
          {images.length < MAX_IMAGES ? (
            <UploadButton
              purpose="product_image"
              label={t("addImage")}
              onUploaded={(upload) => {
                setImages((current) => [...current, { key: upload.objectKey, url: upload.publicUrl }]);
                return undefined;
              }}
            />
          ) : null}
          {product && images.map((i) => i.key).join() !== product.image_keys.join() ? (
            <p className="text-caption text-text-secondary">{t("imagesUnsaved")}</p>
          ) : null}
        </Section>

        <Section title={t("availability")}>
          <ToggleRow label={t("active")} hint={t("activeHint")} checked={form.active} onChange={(active) => { setForm({ ...form, active }); }} />
          <ToggleRow label={t("available")} hint={t("availableHint")} checked={form.available} onChange={(available) => { setForm({ ...form, available }); }} />
          <ToggleRow label={t("trackStock")} hint={t("trackStockHint")} checked={form.trackStock} onChange={(trackStock) => { setForm({ ...form, trackStock }); }} />
          {form.trackStock ? (
            <Field id={`${id}-stock`} label={t("stock")} error={errors.stock}>
              <Input id={`${id}-stock`} inputMode="numeric" className="w-32" value={form.stock} onChange={set("stock")} aria-invalid={errors.stock ? true : undefined} />
            </Field>
          ) : null}
          {merchant.category === "pharmacy" ? (
            <ToggleRow label={t("prescription")} hint={t("prescriptionHint")} checked={form.prescription} onChange={(prescription) => { setForm({ ...form, prescription }); }} />
          ) : null}
        </Section>

        <div className="flex justify-end gap-2">
          <Button asChild variant="ghost">
            <Link href="/menu">{tc("cancel")}</Link>
          </Button>
          <Button type="submit" disabled={save.isPending}>
            {product ? tc("save") : t("create")}
          </Button>
        </div>
      </form>

      {product ? (
        <OptionGroupsEditor merchantId={merchantId} product={product} />
      ) : (
        <p className="text-body-sm text-text-secondary">{t("optionsAfterCreate")}</p>
      )}

      <ConfirmDialog
        open={confirmDelete}
        title={t("deleteTitle", { name: product?.name ?? "" })}
        description={t("deleteBody")}
        confirmLabel={tc("delete")}
        destructive
        pending={remove.isPending}
        onCancel={() => { setConfirmDelete(false); }}
        onConfirm={() => { remove.mutate(); }}
      />
    </div>
  );
}

function ToggleRow({ label, hint, checked, onChange }: { label: string; hint: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <div className="flex items-start justify-between gap-4">
      <span className="flex flex-col">
        <span className="text-body-sm font-semibold">{label}</span>
        <span className="text-caption text-text-secondary">{hint}</span>
      </span>
      <Switch checked={checked} onChange={onChange} label={label} />
    </div>
  );
}
