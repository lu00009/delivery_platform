"use client";

import { Table, TableHead, Td, Th, Tr } from "@/components/table";
import { Field } from "@adamago/ui/components/field";
import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/card";
import { Input } from "@adamago/ui/components/input";
import { toast } from "@adamago/ui/components/toaster";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bike, ClipboardList, Percent } from "lucide-react";
import { useTranslations } from "next-intl";
import { type SubmitEvent, useState } from "react";

import { FormDialog } from "@/components/form-dialog";
import { PageHeader } from "@/components/page-header";
import { DetailSkeleton, QueryError } from "@/components/query-state";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

import { ParcelSettings } from "./parcel-settings";
import { WithdrawalSettings } from "./withdrawal-settings";
import { type Draft, FIELDS, fromDraft, GROUPS, toDraft, validate } from "./settings-fields";

type Settings = Schemas["PlatformSettingsOut"];

const GROUP_ICONS = { fees: Percent, dispatch: Bike, orders: ClipboardList } as const;

const QUERY_KEY = ["admin", "settings"];

/** Every platform setting in one form; saving shows what changes and asks to confirm. */
export function SettingsForm() {
  const t = useTranslations("settings");
  const query = useQuery({
    queryKey: QUERY_KEY,
    queryFn: () => unwrap(api.GET("/api/v1/admin/settings")),
  });

  if (query.isPending) return <DetailSkeleton />;
  if (query.isError) return <QueryError error={query.error} onRetry={() => void query.refetch()} />;
  return (
    <>
      <PageHeader
        title={t("title")}
        description={t("version", { version: query.data.version, time: formatDateTime(query.data.created_at) })}
      />
      {/* Remount on a new version so the form starts from what is in force. */}
      <SettingsEditor key={query.data.version} current={query.data} />
      <ParcelSettings key={`parcels-${String(query.data.version)}`} current={query.data} queryKey={QUERY_KEY} />
      <WithdrawalSettings
        key={`withdrawals-${String(query.data.version)}`}
        current={query.data}
        queryKey={QUERY_KEY}
      />
    </>
  );
}

function SettingsEditor({ current }: { current: Settings }) {
  const t = useTranslations("settings");
  const client = useQueryClient();
  const [draft, setDraft] = useState<Draft>(() => toDraft(current));
  const [errors, setErrors] = useState<ReturnType<typeof validate>>({});
  const [confirming, setConfirming] = useState(false);

  const initial = toDraft(current);
  const changed = FIELDS.filter((field) => draft[field.name] !== initial[field.name]);

  const mutation = useMutation({
    mutationFn: (body: Schemas["PlatformSettingsValues"]) => unwrap(api.PUT("/api/v1/admin/settings", { body })),
    onSuccess: (saved) => {
      client.setQueryData(QUERY_KEY, saved);
      toast.success(t("saved", { version: saved.version }));
    },
  });

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const found = validate(draft);
    setErrors(found);
    if (Object.keys(found).length > 0) {
      toast.error(t("fixErrors"));
      return;
    }
    setConfirming(true);
  }

  function show(field: (typeof FIELDS)[number], value: string): string {
    if (field.kind === "bool") return value === "true" ? t("on") : t("off");
    return `${value} ${t(`unit.${field.kind}`)}`;
  }

  return (
    <>
      <form noValidate onSubmit={submit} className="flex flex-col gap-6">
        {GROUPS.map((group) => (
          <Card key={group}>
            <CardHeader>
              <CardTitle icon={GROUP_ICONS[group]}>{t(`group.${group}`)}</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-4 sm:grid-cols-2">
              {FIELDS.filter((field) => field.group === group).map((field) =>
                field.kind === "bool" ? (
                  <label key={field.name} className="flex items-center gap-3 text-body-sm sm:col-span-2">
                    <input
                      type="checkbox"
                      className="size-4 shrink-0 coarse:size-5"
                      checked={draft[field.name] === "true"}
                      onChange={(event) => {
                        setDraft({ ...draft, [field.name]: String(event.target.checked) });
                      }}
                    />
                    <span className="flex flex-col">
                      <span className="font-medium">{t(`field.${field.name}`)}</span>
                      <span className="text-caption text-text-secondary">{t(`hint.${field.name}`)}</span>
                    </span>
                  </label>
                ) : (
                  <Field
                    key={field.name}
                    label={`${t(`field.${field.name}`)} (${t(`unit.${field.kind}`)})`}
                    hint={t(`hint.${field.name}`)}
                    error={errors[field.name] ? t(`error.${errors[field.name] ?? "invalid"}` as const, { min: field.limits.min, max: field.limits.max }) : null}
                  >
                    {(props) => (
                      <Input
                        {...props}
                        inputMode={field.kind === "seconds" ? "numeric" : "decimal"}
                        value={draft[field.name]}
                        onChange={(event) => {
                          setDraft({ ...draft, [field.name]: event.target.value });
                        }}
                      />
                    )}
                  </Field>
                ),
              )}
            </CardContent>
          </Card>
        ))}
        <div className="flex flex-wrap justify-end gap-2">
          <Button
            type="button"
            variant="ghost"
            disabled={changed.length === 0}
            onClick={() => {
              setDraft(initial);
              setErrors({});
            }}
          >
            {t("discard")}
          </Button>
          <Button type="submit" disabled={changed.length === 0 || mutation.isPending}>
            {t("save")}
          </Button>
        </div>
      </form>
      <FormDialog
        title={t("confirmTitle")}
        description={t("confirmBody", { count: changed.length })}
        confirmLabel={t("confirm")}
        wide
        pending={mutation.isPending}
        onSubmit={() => mutation.mutateAsync(fromDraft(draft))}
        open={confirming}
        onOpenChange={setConfirming}
      >
        <Table>
          <caption className="sr-only">{t("changes")}</caption>
          <TableHead>
            <tr>
              <Th>{t("setting")}</Th>
              <Th>{t("before")}</Th>
              <Th>{t("after")}</Th>
            </tr>
          </TableHead>
          <tbody>
            {changed.map((field) => (
              <Tr key={field.name}>
                <Th scope="row" className="h-11 text-body-sm font-normal">
                  {t(`field.${field.name}`)}
                </Th>
                <Td className="text-text-secondary line-through">{show(field, initial[field.name])}</Td>
                <Td className="font-medium">{show(field, draft[field.name])}</Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      </FormDialog>
    </>
  );
}
