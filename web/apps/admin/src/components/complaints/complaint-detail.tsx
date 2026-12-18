"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Card, CardContent, CardHeader, CardTitle } from "@adamago/ui/components/card";
import { Input } from "@adamago/ui/components/input";
import { toast } from "@adamago/ui/components/toaster";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { type SubmitEvent, useState } from "react";

import { EntityPicker } from "@/components/entity-picker";
import { selectClass } from "@/components/filters";
import { Field, FormDialog, textareaClass } from "@/components/form-dialog";
import { PageHeader } from "@/components/page-header";
import { DetailSkeleton, Fields, QueryError } from "@/components/query-state";
import { StatusBadge } from "@/components/status-badge";
import { api } from "@/lib/api";
import { formatDateTime, formatSantim } from "@/lib/format";
import { usePermissions } from "@/lib/permissions";
import { adminName, searchAdmins } from "@/lib/pickers";

type Complaint = Schemas["ComplaintDetailOut"];
type Status = Schemas["ComplaintStatus"];

const NOTE_MAX = 1000;
/** Where each status can go (mirrors the API's TRANSITIONS; it refuses anything else). */
const NEXT: Record<Status, Status[]> = {
  open: ["in_progress", "resolved", "rejected"],
  in_progress: ["resolved", "rejected"],
  resolved: [],
  rejected: [],
};
const CLOSED = new Set<Status>(["resolved", "rejected"]);
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const RECENT_ORDERS = 10;

export function ComplaintDetail({ id }: { id: string }) {
  const t = useTranslations("complaints");
  const tStatus = useTranslations("complaintStatus");
  const tCategory = useTranslations("complaintCategory");
  const tRole = useTranslations("actorRole");
  const client = useQueryClient();
  const { adminId } = usePermissions();
  const detailKey = ["admin", "complaints", "detail", id];
  const query = useQuery({
    queryKey: detailKey,
    queryFn: () =>
      unwrap(api.GET("/api/v1/admin/complaints/{complaint_id}", { params: { path: { complaint_id: id } } })),
  });
  const mutation = useMutation({
    mutationFn: (call: () => Promise<Complaint>) => call(),
    onSuccess: async (saved) => {
      client.setQueryData(detailKey, saved);
      toast.success(t("saved"));
      await client.invalidateQueries({ queryKey: ["admin", "complaints", "list"] });
    },
  });
  const path = { complaint_id: id };
  const run = (call: () => Promise<Complaint>) => mutation.mutateAsync(call);

  const [note, setNote] = useState("");
  const [noteError, setNoteError] = useState<string | null>(null);

  if (query.isPending) return <DetailSkeleton />;
  if (query.isError) return <QueryError error={query.error} onRetry={() => void query.refetch()} />;
  const complaint = query.data;
  const closed = CLOSED.has(complaint.status);

  function addNote(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!note.trim()) {
      setNoteError(t("noteRequired"));
      return;
    }
    setNoteError(null);
    run(() =>
      unwrap(api.POST("/api/v1/admin/complaints/{complaint_id}/notes", { params: { path }, body: { note: note.trim() } })),
    )
      .then(() => {
        setNote("");
      })
      .catch(() => undefined);
  }

  return (
    <>
      <Link href="/complaints" className="inline-flex items-center gap-1 text-body-sm text-text-secondary hover:underline">
        <ArrowLeft aria-hidden className="size-4" />
        {t("back")}
      </Link>
      <PageHeader
        title={tCategory(complaint.category)}
        description={t("filedBy", { role: tRole(complaint.created_by_role), time: formatDateTime(complaint.created_at) })}
        actions={
          <>
            {complaint.assigned_admin_id !== adminId ? (
              <Button
                variant="secondary"
                disabled={mutation.isPending}
                onClick={() => {
                  void run(() =>
                    unwrap(api.POST("/api/v1/admin/complaints/{complaint_id}/assign", { params: { path }, body: {} })),
                  ).catch(() => undefined);
                }}
              >
                {t("takeIt")}
              </Button>
            ) : null}
            <AssignDialog complaint={complaint} pending={mutation.isPending} run={run} />
            {NEXT[complaint.status].length > 0 ? (
              <StatusDialog complaint={complaint} pending={mutation.isPending} run={run} />
            ) : null}
          </>
        }
      />
      <div className="flex flex-wrap items-center gap-2">
        <StatusBadge status={complaint.status} label={tStatus(complaint.status)} />
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>{t("complaint")}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <p className="whitespace-pre-wrap text-body">{complaint.description}</p>
            <Fields
              items={[
                {
                  label: t("filer"),
                  value:
                    complaint.created_by_role === "customer" ? (
                      <Link className="underline" href={`/customers/${complaint.created_by_user_id}`}>
                        {t("viewCustomer")}
                      </Link>
                    ) : (
                      tRole(complaint.created_by_role)
                    ),
                },
                { label: t("updated"), value: formatDateTime(complaint.updated_at) },
                { label: t("closedAt"), value: formatDateTime(complaint.closed_at) },
                { label: t("resolution"), value: complaint.resolution_note },
              ]}
            />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>{t("order")}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-3">
            {complaint.order_id ? (
              <Link className="underline" href={`/orders/${complaint.order_id}`}>
                {t("viewOrder")}
              </Link>
            ) : (
              <p className="text-body-sm text-text-secondary">{t("noOrder")}</p>
            )}
            {closed ? null : <LinkOrderDialog complaint={complaint} pending={mutation.isPending} run={run} />}
          </CardContent>
        </Card>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>{t("activity")}</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <form noValidate onSubmit={addNote} className="flex flex-col gap-2">
            <Field label={t("addNote")} hint={t("noteHint")} error={noteError}>
              {(props) => (
                <textarea
                  {...props}
                  rows={3}
                  maxLength={NOTE_MAX}
                  className={textareaClass}
                  value={note}
                  onChange={(event) => {
                    setNote(event.target.value);
                  }}
                />
              )}
            </Field>
            <div className="flex justify-end">
              <Button type="submit" size="sm" disabled={mutation.isPending}>
                {t("saveNote")}
              </Button>
            </div>
          </form>
          <ol className="flex flex-col gap-3 border-l border-border pl-4">
            {[...complaint.events].reverse().map((event, index) => (
              <li key={`${event.created_at}-${String(index)}`} className="flex flex-col gap-1 text-body-sm">
                <span className="font-semibold">
                  {event.event_type === "status_changed" && event.to_status
                    ? t("event.status_changed", { status: tStatus(event.to_status) })
                    : t(`event.${event.event_type}`)}
                </span>
                <span className="text-caption text-text-secondary">
                  {formatDateTime(event.created_at)} · {tRole(event.actor_role)}
                  {event.actor_user_id === adminId ? ` (${t("me")})` : ""}
                </span>
                {event.note ? <span className="whitespace-pre-wrap">{event.note}</span> : null}
                {event.event_type === "order_linked" ? (
                  event.order_id ? (
                    <Link className="underline" href={`/orders/${event.order_id}`}>
                      {t("viewOrder")}
                    </Link>
                  ) : (
                    <span>{t("orderUnlinked")}</span>
                  )
                ) : null}
              </li>
            ))}
          </ol>
        </CardContent>
      </Card>
    </>
  );
}

interface DialogProps {
  complaint: Complaint;
  pending: boolean;
  run: (call: () => Promise<Complaint>) => Promise<Complaint>;
}

function AssignDialog({ complaint, pending, run }: DialogProps) {
  const t = useTranslations("complaints");
  const [admin, setAdmin] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  return (
    <FormDialog
      title={t("assignTitle")}
      confirmLabel={t("assign")}
      pending={pending}
      onOpen={() => {
        setAdmin(complaint.assigned_admin_id);
        setError(null);
      }}
      onSubmit={() => {
        if (!admin) {
          setError(t("adminRequired"));
          return false;
        }
        return run(() =>
          unwrap(
            api.POST("/api/v1/admin/complaints/{complaint_id}/assign", {
              params: { path: { complaint_id: complaint.id } },
              body: { admin_id: admin },
            }),
          ),
        );
      }}
      trigger={(open) => (
        <Button variant="ghost" onClick={open}>
          {t("assign")}
        </Button>
      )}
    >
      <EntityPicker
        label={t("assignee")}
        kind="admin"
        value={admin}
        onChange={(option) => {
          setAdmin(option?.id ?? null);
        }}
        search={searchAdmins}
        resolve={adminName}
      />
      {error ? (
        <p role="alert" className="text-caption text-error">
          {error}
        </p>
      ) : null}
    </FormDialog>
  );
}

function StatusDialog({ complaint, pending, run }: DialogProps) {
  const t = useTranslations("complaints");
  const tStatus = useTranslations("complaintStatus");
  const options = NEXT[complaint.status];
  const [status, setStatus] = useState<Status>(options[0] ?? "resolved");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const closing = CLOSED.has(status);
  return (
    <FormDialog
      title={t("statusTitle")}
      confirmLabel={t("changeStatus")}
      pending={pending}
      onOpen={() => {
        setStatus(options[0] ?? "resolved");
        setNote("");
        setError(null);
      }}
      onSubmit={() => {
        if (closing && !note.trim()) {
          setError(t("resolutionRequired"));
          return false;
        }
        return run(() =>
          unwrap(
            api.POST("/api/v1/admin/complaints/{complaint_id}/status", {
              params: { path: { complaint_id: complaint.id } },
              body: { status, resolution_note: closing ? note.trim() : null },
            }),
          ),
        );
      }}
      trigger={(open) => <Button onClick={open}>{t("changeStatus")}</Button>}
    >
      <Field label={t("newStatus")}>
        {(props) => (
          <select
            {...props}
            className={selectClass}
            value={status}
            onChange={(event) => {
              setStatus(event.target.value as Status);
            }}
          >
            {options.map((value) => (
              <option key={value} value={value}>
                {tStatus(value)}
              </option>
            ))}
          </select>
        )}
      </Field>
      {closing ? (
        <Field label={t("resolution")} hint={t("resolutionHint")} error={error}>
          {(props) => (
            <textarea
              {...props}
              rows={4}
              maxLength={NOTE_MAX}
              className={textareaClass}
              value={note}
              onChange={(event) => {
                setNote(event.target.value);
              }}
            />
          )}
        </Field>
      ) : null}
    </FormDialog>
  );
}

const NONE = "";

/** Link an order: one of the customer's recent orders, or any order by its id. */
function LinkOrderDialog({ complaint, pending, run }: DialogProps) {
  const t = useTranslations("complaints");
  const tStatus = useTranslations("orderStatus");
  const [open, setOpen] = useState(false);
  const [pick, setPick] = useState(NONE);
  const [typed, setTyped] = useState("");
  const [error, setError] = useState<string | null>(null);
  const isCustomer = complaint.created_by_role === "customer";
  const recent = useQuery({
    queryKey: ["admin", "orders", "list", { customer_id: complaint.created_by_user_id, page_size: RECENT_ORDERS }],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/admin/orders", {
          params: { query: { customer_id: complaint.created_by_user_id, page_size: RECENT_ORDERS } },
        }),
      ),
    enabled: open && isCustomer,
  });

  function submitWith(orderId: string | null) {
    return run(() =>
      unwrap(
        api.POST("/api/v1/admin/complaints/{complaint_id}/order", {
          params: { path: { complaint_id: complaint.id } },
          body: { order_id: orderId },
        }),
      ),
    );
  }

  return (
    <div className="flex flex-wrap gap-2">
      <FormDialog
        title={t("linkTitle")}
        description={t("linkBody")}
        confirmLabel={t("link")}
        wide
        pending={pending}
        onOpen={() => {
          setOpen(true);
          setPick(NONE);
          setTyped("");
          setError(null);
        }}
        onClose={() => {
          setOpen(false);
        }}
        onSubmit={() => {
          const orderId = pick || typed.trim();
          if (!UUID.test(orderId)) {
            setError(t("orderIdInvalid"));
            return false;
          }
          return submitWith(orderId);
        }}
        trigger={(openDialog) => (
          <Button size="sm" variant="secondary" onClick={openDialog}>
            {complaint.order_id ? t("changeOrder") : t("linkOrder")}
          </Button>
        )}
      >
        {isCustomer ? (
          <fieldset className="flex max-h-72 flex-col gap-1 overflow-y-auto rounded-card border border-border p-2">
            <legend className="px-1 text-body-sm font-semibold">{t("recentOrders")}</legend>
            {recent.isPending ? <p className="p-2 text-body-sm text-text-secondary">{t("loadingOrders")}</p> : null}
            {recent.isError ? (
              <p role="alert" className="p-2 text-body-sm text-error">
                {t("ordersError")}
              </p>
            ) : null}
            {recent.isSuccess && recent.data.items.length === 0 ? (
              <p className="p-2 text-body-sm text-text-secondary">{t("noRecentOrders")}</p>
            ) : null}
            {recent.data?.items.map((order) => (
              <label key={order.id} className="flex items-center gap-2 rounded-input p-2 text-body-sm hover:bg-surface-2">
                <input
                  type="radio"
                  name="order"
                  checked={pick === order.id}
                  onChange={() => {
                    setPick(order.id);
                    setTyped("");
                  }}
                />
                <span className="font-mono font-semibold">{order.short_code}</span>
                <span>
                  {order.merchant_name} · {tStatus(order.status)} · {formatSantim(order.total_santim)} ·{" "}
                  {formatDateTime(order.created_at)}
                </span>
              </label>
            ))}
          </fieldset>
        ) : null}
        <Field label={t("orderId")} hint={t("orderIdHint")} error={error}>
          {(props) => (
            <Input
              {...props}
              value={typed}
              onChange={(event) => {
                setTyped(event.target.value);
                setPick(NONE);
              }}
            />
          )}
        </Field>
      </FormDialog>
      {complaint.order_id ? (
        <Button
          size="sm"
          variant="ghost"
          disabled={pending}
          onClick={() => {
            void submitWith(null).catch(() => undefined);
          }}
        >
          {t("unlink")}
        </Button>
      ) : null}
    </div>
  );
}
