"use client";

import { Select } from "@adamago/ui/components/select";
import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { toast } from "@adamago/ui/components/toaster";

import { ActionDialog } from "@/components/action-dialog";
import { type Column, DataTable } from "@/components/data-table";
import { FilterBar, SearchFilter, SelectFilter } from "@/components/filters";
import { PageHeader } from "@adamago/ui/components/page-header";
import { StatusBadge } from "@/components/status-badge";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { usePermissions } from "@/lib/permissions";
import { compact } from "@/lib/query";
import { oneOf, useUrlState } from "@/lib/url-state";

import { CreateAdminDialog } from "./create-admin-dialog";

type Admin = Schemas["AdminUserOut"];
type Role = Schemas["AdminRoleOut"];

const SORTS = ["created_at", "-created_at", "full_name", "-full_name", "email", "-email", "-last_login_at"] as const;
const STATUSES = ["active", "suspended"] as const;
const LIST_KEY = ["admin", "admins", "list"];

export function AdminsList() {
  const t = useTranslations("admins");
  const tAdmin = useTranslations("admin");
  const tStatus = useTranslations("adminStatus");
  const { get, page } = useUrlState();
  const { adminId } = usePermissions();
  const client = useQueryClient();

  const roles = useQuery({
    queryKey: ["admin", "roles"],
    queryFn: () => unwrap(api.GET("/api/v1/admin/roles")),
  });
  const sort = oneOf(get("sort"), SORTS) ?? "-created_at";
  const params = compact({
    q: get("q"),
    status: oneOf(get("status"), STATUSES),
    role_id: get("role_id"),
    sort,
    page,
  });
  const query = useQuery({
    queryKey: [...LIST_KEY, params],
    queryFn: () => unwrap(api.GET("/api/v1/admin/admins", { params: { query: params } })),
    placeholderData: keepPreviousData,
  });

  async function refresh() {
    await client.invalidateQueries({ queryKey: LIST_KEY });
    await client.invalidateQueries({ queryKey: ["admin", "roles"] });
  }

  const assignRole = useMutation({
    mutationFn: ({ admin, roleId }: { admin: Admin; roleId: string }) =>
      unwrap(
        api.PUT("/api/v1/admin/admins/{admin_id}/role", {
          params: { path: { admin_id: admin.id } },
          body: { role_id: roleId },
        }),
      ),
    onSuccess: async (admin) => {
      toast.success(t("roleChanged", { name: admin.full_name ?? admin.email ?? "" }));
      await refresh();
    },
  });
  const setActive = useMutation({
    mutationFn: ({ admin, active }: { admin: Admin; active: boolean }) => {
      const params = { params: { path: { admin_id: admin.id } } };
      return active
        ? unwrap(api.POST("/api/v1/admin/admins/{admin_id}/reactivate", params))
        : unwrap(api.POST("/api/v1/admin/admins/{admin_id}/deactivate", params));
    },
    onSuccess: async () => {
      toast.success(t("saved"));
      await refresh();
    },
  });

  const roleList: Role[] = roles.data ?? [];

  const columns: Column<Admin>[] = [
    {
      key: "name",
      header: t("name"),
      sort: "full_name",
      cell: (a) => (
        <span className="flex flex-col">
          <span className="font-medium">
            {a.full_name ?? "—"}
            {a.id === adminId ? ` ${t("you")}` : ""}
          </span>
          <span className="text-caption text-text-secondary">{a.phone}</span>
        </span>
      ),
    },
    { key: "email", header: t("email"), sort: "email", cell: (a) => a.email ?? "—" },
    {
      key: "role",
      header: t("role"),
      cell: (a) =>
        a.id === adminId || roleList.length === 0 ? (
          a.role ? tAdmin("roleName", { name: a.role.name }) : tAdmin("noRole")
        ) : (
          <Select
            aria-label={t("roleFor", { name: a.full_name ?? a.email ?? "" })}
            value={a.role?.id ?? ""}
            disabled={assignRole.isPending}
            onChange={(event) => {
              if (event.target.value) assignRole.mutate({ admin: a, roleId: event.target.value });
            }}
          >
            {a.role ? null : <option value="">{tAdmin("noRole")}</option>}
            {roleList.map((role) => (
              <option key={role.id} value={role.id}>
                {tAdmin("roleName", { name: role.name })}
              </option>
            ))}
          </Select>
        ),
    },
    { key: "status", header: t("status"), cell: (a) => <StatusBadge status={a.status} label={tStatus(a.status)} /> },
    { key: "login", secondary: true, header: t("lastLogin"), sort: "-last_login_at", cell: (a) => formatDateTime(a.last_login_at) },
    {
      key: "actions",
      header: t("actions"), actions: true,
      cell: (a) =>
        a.id === adminId ? null : a.status === "active" ? (
          <ActionDialog
            title={t("deactivateTitle", { name: a.full_name ?? a.email ?? "" })}
            description={t("deactivateBody")}
            confirmLabel={t("deactivate")}
            destructive
            pending={setActive.isPending}
            onConfirm={() => setActive.mutateAsync({ admin: a, active: false })}
            trigger={(open) => (
              <Button size="sm" variant="ghost" onClick={open}>
                {t("deactivate")}
              </Button>
            )}
          />
        ) : a.status === "suspended" ? (
          <ActionDialog
            title={t("reactivateTitle", { name: a.full_name ?? a.email ?? "" })}
            confirmLabel={t("reactivate")}
            pending={setActive.isPending}
            onConfirm={() => setActive.mutateAsync({ admin: a, active: true })}
            trigger={(open) => (
              <Button size="sm" variant="ghost" onClick={open}>
                {t("reactivate")}
              </Button>
            )}
          />
        ) : null,
    },
  ];

  return (
    <>
      <PageHeader
        title={t("title")}
        description={t("subtitle")}
        actions={<CreateAdminDialog roles={roleList} onCreated={refresh} />}
      />
      <FilterBar>
        <SearchFilter label={t("search")} placeholder={t("searchPlaceholder")} />
        <SelectFilter name="status" label={t("status")} options={STATUSES.map((s) => ({ value: s, label: tStatus(s) }))} />
        <SelectFilter
          name="role_id"
          label={t("role")}
          options={roleList.map((r) => ({ value: r.id, label: tAdmin("roleName", { name: r.name }) }))}
        />
      </FilterBar>
      <DataTable
        caption={t("title")}
        columns={columns}
        data={query.data}
        isPending={query.isPending}
        error={query.error}
        onRetry={() => void query.refetch()}
        rowKey={(a) => a.id}
        sort={sort}
        emptyText={t("empty")}
      />
      {roleList.length > 0 ? (
        <section aria-labelledby="roles" className="flex flex-col gap-3">
          <h2 id="roles" className="font-display text-title">
            {t("roles")}
          </h2>
          <ul className="grid gap-3 md:grid-cols-2">
            {roleList.map((role) => (
              <li key={role.id} className="flex flex-col gap-2 rounded-card border border-border bg-surface p-4">
                <span className="text-label">
                  {tAdmin("roleName", { name: role.name })}{" "}
                  <span className="text-caption text-text-secondary">{t("adminCount", { count: role.admin_count })}</span>
                </span>
                <span className="text-body-sm text-text-secondary">{role.description}</span>
                <span className="flex flex-wrap gap-1">
                  {role.permissions.map((permission) => (
                    <code key={permission} className="rounded-input bg-surface-2 px-1.5 py-0.5 font-mono text-caption">
                      {permission}
                    </code>
                  ))}
                </span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </>
  );
}
