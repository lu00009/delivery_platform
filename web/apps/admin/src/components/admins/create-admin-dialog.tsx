"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Input } from "@adamago/ui/components/input";
import { Label } from "@adamago/ui/components/label";
import { useMutation } from "@tanstack/react-query";
import { UserPlus } from "lucide-react";
import { useTranslations } from "next-intl";
import { type SubmitEvent, useId, useRef, useState } from "react";
import { toast } from "@adamago/ui/components/toaster";

import { selectClass } from "@/components/filters";
import { api } from "@/lib/api";

type Role = Schemas["AdminRoleOut"];

const MIN_PASSWORD = 12;
const EMPTY = { full_name: "", email: "", phone: "", password: "", role_id: "" };

/** "New admin": name, email, phone, initial password and role. */
export function CreateAdminDialog({ roles, onCreated }: { roles: Role[]; onCreated: () => Promise<void> }) {
  const t = useTranslations("admins");
  const tAdmin = useTranslations("admin");
  const tActions = useTranslations("actions");
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const ids = { name: useId(), email: useId(), phone: useId(), password: useId(), role: useId() };
  const [form, setForm] = useState(EMPTY);
  const [error, setError] = useState<string | null>(null);

  const create = useMutation({
    mutationFn: () =>
      unwrap(
        api.POST("/api/v1/admin/admins", {
          body: {
            full_name: form.full_name.trim(),
            email: form.email.trim(),
            phone: form.phone.trim(),
            password: form.password,
            role_id: form.role_id,
          },
        }),
      ),
    onSuccess: async (admin) => {
      toast.success(t("created", { email: admin.email ?? "" }));
      dialog.current?.close();
      await onCreated();
    },
  });

  function update(field: keyof typeof EMPTY) {
    return (event: { target: { value: string } }) => {
      setForm((current) => ({ ...current, [field]: event.target.value }));
    };
  }

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!form.full_name.trim() || !form.email.trim() || !form.phone.trim() || !form.role_id) {
      setError(t("allFieldsRequired"));
      return;
    }
    if (form.password.length < MIN_PASSWORD) {
      setError(t("passwordTooShort", { min: MIN_PASSWORD }));
      return;
    }
    setError(null);
    create.mutate();
  }

  return (
    <>
      <Button
        onClick={() => {
          setForm({ ...EMPTY, role_id: roles.find((r) => r.name === "support")?.id ?? "" });
          setError(null);
          dialog.current?.showModal();
        }}
        disabled={roles.length === 0}
      >
        <UserPlus aria-hidden />
        {t("create")}
      </Button>
      <dialog
        ref={dialog}
        aria-labelledby={titleId}
        className="w-full max-w-md rounded-card border border-border bg-surface p-0 text-text backdrop:bg-text/40"
      >
        <form noValidate onSubmit={submit} className="flex flex-col gap-4 p-6">
          <h2 id={titleId} className="font-display text-h2">
            {t("createTitle")}
          </h2>
          <div className="flex flex-col gap-2">
            <Label htmlFor={ids.name}>{t("name")}</Label>
            <Input id={ids.name} value={form.full_name} onChange={update("full_name")} autoComplete="off" />
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor={ids.email}>{t("email")}</Label>
            <Input id={ids.email} type="email" value={form.email} onChange={update("email")} autoComplete="off" />
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor={ids.phone}>{t("phone")}</Label>
            <Input id={ids.phone} type="tel" value={form.phone} onChange={update("phone")} placeholder="0911223344" />
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor={ids.password}>{t("initialPassword")}</Label>
            <Input
              id={ids.password}
              type="password"
              value={form.password}
              onChange={update("password")}
              autoComplete="new-password"
            />
            <p className="text-caption text-text-secondary">{t("passwordHint", { min: MIN_PASSWORD })}</p>
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor={ids.role}>{t("role")}</Label>
            <select id={ids.role} className={selectClass} value={form.role_id} onChange={update("role_id")}>
              {roles.map((role) => (
                <option key={role.id} value={role.id}>
                  {tAdmin("roleName", { name: role.name })}
                </option>
              ))}
            </select>
          </div>
          {error ? (
            <p role="alert" className="text-body-sm text-error">
              {error}
            </p>
          ) : null}
          <div className="flex justify-end gap-2">
            <Button
              type="button"
              variant="ghost"
              onClick={() => {
                dialog.current?.close();
              }}
            >
              {tActions("cancel")}
            </Button>
            <Button type="submit" disabled={create.isPending}>
              {t("create")}
            </Button>
          </div>
        </form>
      </dialog>
    </>
  );
}
