"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";

import { type Column, DataTable } from "@/components/data-table";
import { FilterBar, SearchFilter, SelectFilter } from "@/components/filters";
import { PageHeader } from "@/components/page-header";
import { Initials } from "@/components/person";
import { StatusBadge } from "@/components/status-badge";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { compact } from "@/lib/query";
import { oneOf, useUrlState } from "@/lib/url-state";

type Courier = Schemas["CourierSummaryOut"];
type Status = Schemas["CourierStatus"];
type Vehicle = Schemas["VehicleType"];

const STATUSES: Status[] = ["submitted", "approved", "rejected", "suspended", "draft"];
const VEHICLES: Vehicle[] = ["motorbike", "bajaj", "bicycle", "car"];
const SORTS = ["updated_at", "-updated_at", "created_at", "-created_at", "full_name", "-full_name"] as const;
const ALL = "all";

export function CouriersList() {
  const t = useTranslations("couriers");
  const tStatus = useTranslations("courierStatus");
  const tVehicle = useTranslations("vehicle");
  const router = useRouter();
  const { get, page } = useUrlState();

  const statusParam = get("status");
  const status = statusParam === ALL ? undefined : (oneOf(statusParam, STATUSES) ?? "submitted");
  const sort = oneOf(get("sort"), SORTS) ?? "updated_at";
  const online = oneOf(get("is_online"), ["true", "false"] as const);
  const params = compact({
    status,
    vehicle_type: oneOf(get("vehicle_type"), VEHICLES),
    is_online: online === undefined ? undefined : online === "true",
    q: get("q"),
    sort,
    page,
  });

  const query = useQuery({
    queryKey: ["admin", "couriers", "list", params],
    queryFn: () => unwrap(api.GET("/api/v1/admin/couriers", { params: { query: params } })),
    placeholderData: keepPreviousData,
  });

  const columns: Column<Courier>[] = [
    {
      key: "name",
      header: t("name"),
      sort: "full_name",
      cell: (c) => (
        <span className="flex items-center gap-2.5">
          <Initials name={c.full_name} />
          <Link href={`/couriers/${c.id}`} className="font-semibold hover:underline">
            {c.full_name}
          </Link>
        </span>
      ),
    },
    { key: "phone", header: t("phone"), cell: (c) => c.phone ?? "—" },
    {
      key: "vehicle",
      header: t("vehicle"),
      cell: (c) => (c.plate_number ? `${tVehicle(c.vehicle_type)} · ${c.plate_number}` : tVehicle(c.vehicle_type)),
    },
    {
      key: "status",
      header: t("status"),
      cell: (c) => (
        <span className="flex flex-wrap items-center gap-2">
          <StatusBadge status={c.status} label={tStatus(c.status)} />
          {c.is_online ? <StatusBadge status="active" label={t("online")} /> : null}
        </span>
      ),
    },
    { key: "updated", secondary: true, header: t("updated"), sort: "updated_at", cell: (c) => formatDateTime(c.updated_at) },
    { key: "created", secondary: true, header: t("created"), sort: "created_at", cell: (c) => formatDateTime(c.created_at) },
  ];

  return (
    <>
      <PageHeader title={t("title")} description={t("subtitle")} />
      <FilterBar>
        <SearchFilter label={t("search")} placeholder={t("searchPlaceholder")} />
        <SelectFilter
          name="status"
          label={t("status")}
          allLabel={t("queue")}
          options={[
            { value: ALL, label: t("allStatuses") },
            ...STATUSES.filter((s) => s !== "submitted").map((s) => ({ value: s, label: tStatus(s) })),
          ]}
        />
        <SelectFilter
          name="vehicle_type"
          label={t("vehicle")}
          options={VEHICLES.map((v) => ({ value: v, label: tVehicle(v) }))}
        />
        <SelectFilter
          name="is_online"
          label={t("onlineFilter")}
          options={[
            { value: "true", label: t("online") },
            { value: "false", label: t("offline") },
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
        sort={sort}
        emptyText={status === "submitted" ? t("emptyQueue") : t("empty")}
        onRowClick={(c) => {
          router.push(`/couriers/${c.id}`);
        }}
      />
    </>
  );
}
