"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";

import { type Column, DataTable } from "@/components/data-table";
import { FilterBar, SelectFilter } from "@/components/filters";
import { PageHeader } from "@adamago/ui/components/page-header";
import { StatusBadge } from "@/components/status-badge";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { usePermissions } from "@/lib/permissions";
import { compact } from "@/lib/query";
import { oneOf, useUrlState } from "@/lib/url-state";

type Complaint = Schemas["ComplaintOut"];
type Status = Schemas["ComplaintStatus"];
type Category = Schemas["ComplaintCategory"];

export const COMPLAINT_STATUSES: Status[] = ["open", "in_progress", "resolved", "rejected"];
export const COMPLAINT_CATEGORIES: Category[] = [
  "late_delivery",
  "missing_or_wrong_items",
  "quality",
  "payment",
  "payout",
  "behaviour",
  "app_problem",
  "other",
];
const OWNERS = ["mine", "unassigned"] as const;
const ALL = "all";
const EXCERPT = 120;

/** Complaints from customers, merchants and couriers; open ones first by default. */
export function ComplaintsInbox() {
  const t = useTranslations("complaints");
  const tStatus = useTranslations("complaintStatus");
  const tCategory = useTranslations("complaintCategory");
  const tRole = useTranslations("actorRole");
  const router = useRouter();
  const { adminId } = usePermissions();
  const { get, page } = useUrlState();

  const rawStatus = get("status");
  const status = rawStatus === ALL ? undefined : (oneOf(rawStatus, COMPLAINT_STATUSES) ?? "open");
  const owner = oneOf(get("owner"), OWNERS);
  const params = compact({
    status,
    category: oneOf(get("category"), COMPLAINT_CATEGORIES),
    assigned_admin_id: owner === "mine" ? adminId : undefined,
    unassigned: owner === "unassigned" ? true : undefined,
    page,
  });
  const query = useQuery({
    queryKey: ["admin", "complaints", "list", params],
    queryFn: () => unwrap(api.GET("/api/v1/admin/complaints", { params: { query: params } })),
    placeholderData: keepPreviousData,
  });

  const columns: Column<Complaint>[] = [
    {
      key: "description",
      header: t("complaint"),
      cell: (c) => (
        <Link href={`/complaints/${c.id}`} className="flex flex-col hover:underline">
          <span className="font-medium">{tCategory(c.category)}</span>
          <span className="text-caption text-text-secondary">
            {c.description.length > EXCERPT ? `${c.description.slice(0, EXCERPT)}…` : c.description}
          </span>
        </Link>
      ),
    },
    { key: "from", header: t("from"), cell: (c) => tRole(c.created_by_role) },
    { key: "status", header: t("status"), cell: (c) => <StatusBadge status={c.status} label={tStatus(c.status)} /> },
    {
      key: "assignee",
      header: t("assignee"),
      cell: (c) =>
        c.assigned_admin_id === null ? t("unassigned") : c.assigned_admin_id === adminId ? t("me") : t("someoneElse"),
    },
    { key: "order", header: t("order"), cell: (c) => (c.order_id ? t("linked") : "—") },
    { key: "created", secondary: true, header: t("created"), cell: (c) => formatDateTime(c.created_at) },
    { key: "updated", secondary: true, header: t("updated"), cell: (c) => formatDateTime(c.updated_at) },
  ];

  return (
    <>
      <PageHeader title={t("title")} description={t("subtitle")} />
      <FilterBar>
        <SelectFilter
          name="status"
          label={t("status")}
          allLabel={tStatus("open")}
          options={[
            { value: ALL, label: t("allStatuses") },
            ...COMPLAINT_STATUSES.filter((s) => s !== "open").map((s) => ({ value: s, label: tStatus(s) })),
          ]}
        />
        <SelectFilter
          name="category"
          label={t("category")}
          options={COMPLAINT_CATEGORIES.map((c) => ({ value: c, label: tCategory(c) }))}
        />
        <SelectFilter
          name="owner"
          label={t("assignee")}
          allLabel={t("anyone")}
          options={[
            { value: "mine", label: t("mine") },
            { value: "unassigned", label: t("unassigned") },
          ]}
        />
      </FilterBar>
      <DataTable
        caption={t("title")}
        columns={columns}
        data={query.data}
        isPending={query.isPending}
        error={query.error}
        onRetry={() => void query.refetch()}
        rowKey={(c) => c.id}
        sort=""
        emptyText={status === "open" ? t("emptyOpen") : t("empty")}
        onRowClick={(c) => {
          router.push(`/complaints/${c.id}`);
        }}
      />
    </>
  );
}
