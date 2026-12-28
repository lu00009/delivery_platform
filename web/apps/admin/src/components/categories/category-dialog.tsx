"use client";

import { Field } from "@adamago/ui/components/field";
import { Select } from "@adamago/ui/components/select";
import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Input } from "@adamago/ui/components/input";
import { toast } from "@adamago/ui/components/toaster";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { FormDialog } from "@/components/form-dialog";
import { api } from "@/lib/api";

type Category = Schemas["CategoryAdminOut"];
type MerchantCategory = Schemas["MerchantCategory"];

const NAME_MAX = 100;
const SLUG = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const NAMES = ["name_en", "name_am", "name_om"] as const;
type NameField = (typeof NAMES)[number];
const TOP = "";

/** "Fresh Fruit & Veg" -> "fresh-fruit-veg". */
function slugify(text: string): string {
  return text
    .toLowerCase()
    .normalize("NFKD")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, NAME_MAX);
}

const MAX_SORT_ORDER = 100_000;

/** A new category goes after its siblings. */
function nextSortOrder(categories: Category[], parentId: string | null): number {
  const siblings = categories.filter((c) => c.parent_id === parentId).map((c) => c.sort_order);
  return Math.min(MAX_SORT_ORDER, siblings.length === 0 ? 0 : Math.max(...siblings) + 1);
}

/** The ids of `id` and everything under it (it cannot become its own parent). */
function subtree(categories: Category[], id: string): Set<string> {
  const ids = new Set([id]);
  let grew = true;
  while (grew) {
    grew = false;
    for (const c of categories) {
      if (c.parent_id && ids.has(c.parent_id) && !ids.has(c.id)) {
        ids.add(c.id);
        grew = true;
      }
    }
  }
  return ids;
}

/** Create a category (under `parentId`) or edit `category`: three names, slug, parent, active. */
export function CategoryDialog({
  merchantCategory,
  categories,
  category,
  parentId,
  triggerLabel,
  primary,
}: {
  merchantCategory: MerchantCategory;
  categories: Category[];
  category?: Category;
  parentId?: string | null;
  triggerLabel: string;
  primary?: boolean;
}) {
  const t = useTranslations("categories");
  const client = useQueryClient();
  const [names, setNames] = useState<Record<NameField, string>>({ name_en: "", name_am: "", name_om: "" });
  const [slug, setSlug] = useState("");
  const [slugEdited, setSlugEdited] = useState(false);
  const [parent, setParent] = useState(TOP);
  const [active, setActive] = useState(true);
  const [errors, setErrors] = useState<Partial<Record<NameField | "slug", string>>>({});

  const excluded = category ? subtree(categories, category.id) : new Set<string>();
  const parents = categories.filter((c) => !excluded.has(c.id)).sort((a, b) => a.name_en.localeCompare(b.name_en));

  const mutation = useMutation({
    mutationFn: () => {
      const body = {
        name_en: names.name_en.trim(),
        name_am: names.name_am.trim(),
        name_om: names.name_om.trim(),
        slug,
        parent_id: parent || null,
        is_active: active,
      };
      return category
        ? unwrap(
            api.PATCH("/api/v1/admin/categories/{category_id}", {
              params: { path: { category_id: category.id } },
              body,
            }),
          )
        : unwrap(
            api.POST("/api/v1/admin/categories", {
              body: { ...body, merchant_category: merchantCategory, sort_order: nextSortOrder(categories, body.parent_id) },
            }),
          );
    },
    onSuccess: async () => {
      toast.success(t("saved"));
      await client.invalidateQueries({ queryKey: ["admin", "categories"] });
    },
  });

  return (
    <FormDialog
      title={category ? t("editTitle", { name: category.name_en }) : t("newTitle")}
      confirmLabel={category ? t("save") : t("create")}
      wide
      pending={mutation.isPending}
      onOpen={() => {
        setNames({
          name_en: category?.name_en ?? "",
          name_am: category?.name_am ?? "",
          name_om: category?.name_om ?? "",
        });
        setSlug(category?.slug ?? "");
        setSlugEdited(Boolean(category));
        setParent(category ? (category.parent_id ?? TOP) : (parentId ?? TOP));
        setActive(category?.is_active ?? true);
        setErrors({});
      }}
      onSubmit={() => {
        const found: Partial<Record<NameField | "slug", string>> = {};
        for (const name of NAMES) if (!names[name].trim()) found[name] = t("nameRequired");
        if (!SLUG.test(slug)) found.slug = t("slugInvalid");
        setErrors(found);
        if (Object.keys(found).length > 0) return false;
        return mutation.mutateAsync();
      }}
      trigger={(open) => (
        <Button size={primary ? "default" : "sm"} variant={primary ? "primary" : "ghost"} onClick={open}>
          {triggerLabel}
        </Button>
      )}
    >
      <div className="grid gap-3 sm:grid-cols-3">
        {NAMES.map((name) => (
          <Field key={name} label={t(name)} error={errors[name]}>
            {(props) => (
              <Input
                {...props}
                lang={name.slice(5)}
                maxLength={NAME_MAX}
                value={names[name]}
                onChange={(event) => {
                  const value = event.target.value;
                  setNames({ ...names, [name]: value });
                  if (name === "name_en" && !slugEdited) setSlug(slugify(value));
                }}
              />
            )}
          </Field>
        ))}
      </div>
      <Field label={t("slug")} hint={t("slugHint")} error={errors.slug}>
        {(props) => (
          <Input
            {...props}
            maxLength={NAME_MAX}
            value={slug}
            onChange={(event) => {
              setSlug(event.target.value);
              setSlugEdited(true);
            }}
          />
        )}
      </Field>
      <Field label={t("parent")}>
        {(props) => (
          <Select
            {...props}
            value={parent}
            onChange={(event) => {
              setParent(event.target.value);
            }}
          >
            <option value={TOP}>{t("topLevel")}</option>
            {parents.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name_en}
              </option>
            ))}
          </Select>
        )}
      </Field>
      <label className="flex items-center gap-3 text-body-sm">
        <input
          type="checkbox"
          className="size-4 shrink-0 coarse:size-5"
          checked={active}
          onChange={(event) => {
            setActive(event.target.checked);
          }}
        />
        {t("activeLabel")}
      </label>
    </FormDialog>
  );
}
