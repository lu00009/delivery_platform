"use client";

import { IconButton } from "@adamago/ui/components/icon-button";
import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Input } from "@adamago/ui/components/input";
import { cn } from "@adamago/ui/lib/cn";
import { useMutation, useQueryClient, type UseQueryResult } from "@tanstack/react-query";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { type SubmitEvent, useId, useState } from "react";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { Dialog, DialogFooter } from "@adamago/ui/components/dialog";
import { Field } from "@adamago/ui/components/field";
import { ListSkeleton, QueryError } from "@/components/query-state";
import { api } from "@/lib/api";
import { useErrorToast } from "@/lib/errors";

import { menuKeys, type Section } from "./queries";

/** Sections: pick one to filter the products; add, rename, reorder, delete (only empty ones). */
export function SectionsPanel({
  merchantId,
  query,
  selected,
  onSelect,
}: {
  merchantId: string;
  query: UseQueryResult<Schemas["SectionListOut"]>;
  selected: string | null;
  onSelect: (id: string | null) => void;
}) {
  const t = useTranslations("menu");
  const client = useQueryClient();
  const showError = useErrorToast();
  const [editing, setEditing] = useState<Section | "new" | null>(null);
  const [deleting, setDeleting] = useState<Section | null>(null);
  const done = async () => {
    setEditing(null);
    setDeleting(null);
    await client.invalidateQueries({ queryKey: menuKeys.all(merchantId) });
  };
  const save = useMutation({
    mutationFn: ({ id, name, sortOrder }: { id: string | null; name: string; sortOrder: number }) =>
      id
        ? unwrap(
            api.PATCH("/api/v1/merchants/{merchant_id}/sections/{section_id}", {
              params: { path: { merchant_id: merchantId, section_id: id } },
              body: { name, sort_order: sortOrder },
            }),
          )
        : unwrap(
            api.POST("/api/v1/merchants/{merchant_id}/sections", {
              params: { path: { merchant_id: merchantId } },
              body: { name, sort_order: sortOrder },
            }),
          ),
    meta: { silent: true },
    onError: showError,
    onSuccess: done,
  });
  const remove = useMutation({
    mutationFn: (id: string) =>
      unwrap(
        api.DELETE("/api/v1/merchants/{merchant_id}/sections/{section_id}", {
          params: { path: { merchant_id: merchantId, section_id: id } },
        }),
      ),
    meta: { silent: true },
    onError: showError,
    onSuccess: async (_, id) => {
      if (selected === id) onSelect(null);
      await done();
    },
  });
  const sections = query.data?.items ?? [];

  return (
    <aside className="flex flex-col gap-3 lg:w-56 lg:shrink-0" aria-label={t("sections")}>
      <div className="flex items-center justify-between">
        <h2 className="text-label">{t("sections")}</h2>
        <IconButton size="sm" label={t("addSection")} onClick={() => { setEditing("new"); }}>
          <Plus aria-hidden />
        </IconButton>
      </div>
      {query.isPending ? <ListSkeleton rows={3} /> : null}
      {query.isError ? <QueryError error={query.error} onRetry={() => { void query.refetch(); }} /> : null}
      {query.isSuccess ? (
        <ul className="flex flex-col gap-0.5">
          <li className="flex">
            <SectionButton active={selected === null} label={t("allSections")} onClick={() => { onSelect(null); }} />
          </li>
          {sections.map((section) => (
            <li key={section.id} className="group flex items-center gap-1">
              <SectionButton active={selected === section.id} label={section.name} onClick={() => { onSelect(section.id); }} />
              <IconButton size="sm" label={t("renameSection", { name: section.name })} onClick={() => { setEditing(section); }}>
                <Pencil aria-hidden />
              </IconButton>
              <IconButton size="sm" label={t("deleteSection", { name: section.name })} onClick={() => { setDeleting(section); }}>
                <Trash2 aria-hidden />
              </IconButton>
            </li>
          ))}
        </ul>
      ) : null}
      {query.isSuccess && sections.length === 0 ? (
        <Button variant="secondary" onClick={() => { setEditing("new"); }}>
          {t("addFirstSection")}
        </Button>
      ) : null}
      <SectionDialog
        key={editing === null ? "closed" : editing === "new" ? "new" : editing.id}
        section={editing}
        nextSortOrder={sections.length}
        pending={save.isPending}
        onCancel={() => { setEditing(null); }}
        onSave={(name, sortOrder) => {
          save.mutate({ id: editing && editing !== "new" ? editing.id : null, name, sortOrder });
        }}
      />
      <ConfirmDialog
        open={deleting !== null}
        title={t("deleteSectionTitle", { name: deleting?.name ?? "" })}
        description={t("deleteSectionBody")}
        confirmLabel={t("delete")}
        destructive
        pending={remove.isPending}
        onCancel={() => { setDeleting(null); }}
        onConfirm={() => {
          if (deleting) remove.mutate(deleting.id);
        }}
      />
    </aside>
  );
}

function SectionButton({ active, label, onClick }: { active: boolean; label: string; onClick: () => void }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={cn(
        "min-h-control flex-1 truncate rounded-input px-3 text-left text-body-sm transition-colors",
        active ? "bg-surface-2 font-medium text-text" : "text-text-secondary hover:bg-surface-2 hover:text-text",
      )}
    >
      {label}
    </button>
  );
}

function SectionDialog({
  section,
  nextSortOrder,
  pending,
  onCancel,
  onSave,
}: {
  section: Section | "new" | null;
  nextSortOrder: number;
  pending: boolean;
  onCancel: () => void;
  onSave: (name: string, sortOrder: number) => void;
}) {
  const t = useTranslations("menu");
  const tc = useTranslations("common");
  const id = useId();
  const existing = section && section !== "new" ? section : null;
  const [name, setName] = useState(existing?.name ?? "");
  const [order, setOrder] = useState(String(existing?.sort_order ?? nextSortOrder));
  const [error, setError] = useState<string | null>(null);
  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!name.trim()) {
      setError(t("sectionNameRequired"));
      return;
    }
    if (!/^\d{1,6}$/.test(order.trim()) || Number(order) > 100_000) {
      setError(t("sortOrderInvalid"));
      return;
    }
    onSave(name.trim(), Number.parseInt(order, 10));
  }
  return (
    <Dialog open={section !== null} onClose={onCancel} title={existing ? t("renameSectionTitle") : t("addSection")}>
      <form noValidate onSubmit={submit} className="flex flex-col gap-4">
        <Field id={`${id}-name`} label={t("sectionName")} error={error}>
          <Input id={`${id}-name`} maxLength={100} value={name} autoFocus onChange={(e) => { setName(e.target.value); }} />
        </Field>
        <Field id={`${id}-order`} label={t("sortOrder")} hint={t("sortOrderHint")}>
          <Input id={`${id}-order`} inputMode="numeric" value={order} onChange={(e) => { setOrder(e.target.value); }} />
        </Field>
        <DialogFooter>
          <Button type="button" variant="secondary" onClick={onCancel}>
            {tc("cancel")}
          </Button>
          <Button type="submit" disabled={pending}>
            {tc("save")}
          </Button>
        </DialogFooter>
      </form>
    </Dialog>
  );
}
