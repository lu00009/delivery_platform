"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { type Column, DataTable } from "@/components/data-table";
import { DateFilter, FilterBar, SearchFilter, SelectFilter } from "@/components/filters";
import { PageHeader } from "@adamago/ui/components/page-header";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { compact } from "@/lib/query";
import { oneOf, useUrlState } from "@/lib/url-state";

type Entry = Schemas["AuditLogOut"];

const SORTS = ["created_at", "-created_at"] as const;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
/** Detail pages for the entity types that have one. */
const ENTITY_PAGES: Record<string, string> = {
  merchant: "/merchants",
  courier: "/couriers",
  customer: "/customers",
};

function Change({ entry }: { entry: Entry }) {
  const t = useTranslations("audit");
  const [open, setOpen] = useState(false);
  if (!entry.before && !entry.after) return null;
  return (
    <div className="flex flex-col gap-2">
      <Button
        size="sm"
        variant="link"
        aria-expanded={open}
        onClick={() => {
          setOpen((value) => !value);
        }}
      >
        {open ? t("hideChange") : t("showChange")}
      </Button>
      {open ? (
        <div className="grid gap-2 md:grid-cols-2">
          <pre className="overflow-x-auto rounded-input bg-surface-2 p-2 text-caption">
            {t("before")}: {JSON.stringify(entry.before, null, 2)}
          </pre>
          <pre className="overflow-x-auto rounded-input bg-surface-2 p-2 text-caption">
            {t("after")}: {JSON.stringify(entry.after, null, 2)}
          </pre>
        </div>
      ) : null}
    </div>
  );
}

export function AuditLogList() {
  const t = useTranslations("audit");
  const { get, set, page } = useUrlState();

  const entityTypes = useQuery({
    queryKey: ["admin", "audit", "entity-types"],
    queryFn: () => unwrap(api.GET("/api/v1/admin/audit-logs/entity-types")),
  });
  const sort = oneOf(get("sort"), SORTS) ?? "-created_at";
  const entityId = get("entity_id");
  const actorId = get("actor_user_id");
  const params = compact({
    actor: get("actor"),
    actor_user_id: actorId && UUID.test(actorId) ? actorId : undefined,
    entity_type: get("entity_type"),
    entity_id: entityId && UUID.test(entityId) ? entityId : undefined,
    action: get("action"),
    from: get("from"),
    to: get("to"),
    sort,
    page,
  });
  const query = useQuery({
    queryKey: ["admin", "audit", "list", params],
    queryFn: () => unwrap(api.GET("/api/v1/admin/audit-logs", { params: { query: params } })),
    placeholderData: keepPreviousData,
  });

  const columns: Column<Entry>[] = [
    { key: "when", header: t("when"), sort: "created_at", cell: (e) => formatDateTime(e.created_at) },
    {
      key: "actor",
      header: t("actor"),
      cell: (e) => (
        <button
          type="button"
          className="flex flex-col text-left hover:underline"
          title={t("filterByActor")}
          onClick={() => {
            set({ actor_user_id: e.actor.id, actor: null });
          }}
        >
          <span className="font-medium">{e.actor.full_name ?? e.actor.email ?? e.actor.id}</span>
          {e.actor.full_name && e.actor.email ? (
            <span className="text-caption text-text-secondary">{e.actor.email}</span>
          ) : null}
        </button>
      ),
    },
    { key: "action", header: t("action"), cell: (e) => <code className="text-caption">{e.action}</code> },
    {
      key: "entity",
      header: t("entity"),
      cell: (e) => {
        const base = ENTITY_PAGES[e.entity_type];
        return (
          <span className="flex flex-col">
            <span>{e.entity_type}</span>
            {base ? (
              <Link className="font-mono text-caption hover:underline" href={`${base}/${e.entity_id}`}>
                {e.entity_id}
              </Link>
            ) : (
              <button
                type="button"
                className="text-left font-mono text-caption hover:underline"
                title={t("filterByEntity")}
                onClick={() => {
                  set({ entity_type: e.entity_type, entity_id: e.entity_id });
                }}
              >
                {e.entity_id}
              </button>
            )}
          </span>
        );
      },
    },
    { key: "change", header: t("change"), cell: (e) => <Change entry={e} /> },
    { key: "ip", secondary: true, header: t("ip"), cell: (e) => e.ip ?? "—" },
  ];

  const filtered = ["actor", "actor_user_id", "entity_type", "entity_id", "action", "from", "to"].some((name) =>
    Boolean(get(name)),
  );

  return (
    <>
      <PageHeader title={t("title")} description={t("subtitle")} />
      <FilterBar>
        <SearchFilter name="actor" label={t("actor")} placeholder={t("actorPlaceholder")} />
        <SelectFilter
          name="entity_type"
          label={t("entity")}
          options={(entityTypes.data ?? []).map((type) => ({ value: type, label: type }))}
        />
        <SearchFilter name="entity_id" label={t("entityId")} placeholder={t("entityIdPlaceholder")} />
        <SearchFilter name="action" label={t("action")} placeholder="merchant.approve" />
        <DateFilter name="from" label={t("from")} />
        <DateFilter name="to" label={t("to")} />
        {filtered ? (
          <Button
            variant="ghost"
            onClick={() => {
              set({ actor: null, actor_user_id: null, entity_type: null, entity_id: null, action: null, from: null, to: null });
            }}
          >
            {t("clear")}
          </Button>
        ) : null}
      </FilterBar>
      {actorId ? <p className="text-body-sm text-text-secondary">{t("actorFiltered")}</p> : null}
      <DataTable
        caption={t("title")}
        columns={columns}
        data={query.data}
        isPending={query.isPending}
        error={query.error}
        onRetry={() => void query.refetch()}
        rowKey={(e) => e.id}
        sort={sort}
        emptyText={filtered ? t("emptyFiltered") : t("empty")}
      />
    </>
  );
}
