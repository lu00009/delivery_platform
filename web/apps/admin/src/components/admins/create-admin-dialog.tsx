"use client";

import { Select } from "@adamago/ui/components/select";
import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Input } from "@adamago/ui/components/input";
import { Dialog, DialogFooter } from "@adamago/ui/components/dialog";
import { Field, FieldError } from "@adamago/ui/components/field";
import { useMutation } from "@tanstack/react-query";
import { UserPlus } from "lucide-react";
import { useTranslations } from "next-intl";
import { type SubmitEvent, useState } from "react";
import { toast } from "@adamago/ui/components/toaster";

import { api } from "@/lib/api";

type Role = Schemas["AdminRoleOut"];

const MIN_PASSWORD = 12;
const EMPTY = { full_name: "", email: "", phone: "", password: "", role_id: "" };

/** "New admin": name, email, phone, initial password and role. */
export function CreateAdminDialog({ roles, onCreated }: { roles: Role[]; onCreated: () => Promise<void> }) {
  const t = useTranslations("admins");
  const tAdmin = useTranslations("admin");
  const tActions = useTranslations("actions");
  const [open, setOpen] = useState(false);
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
      setOpen(false);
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
          setOpen(true);
        }}
        disabled={roles.length === 0}
      >
        <UserPlus aria-hidden />
        {t("create")}
      </Button>
      <Dialog
        open={open}
        onClose={() => {
          setOpen(false);
        }}
        title={t("createTitle")}
      >
        <form noValidate onSubmit={submit} className="flex flex-col gap-4">
          <Field label={t("name")} required>
            {(props) => (
              <Input {...props} value={form.full_name} onChange={update("full_name")} autoComplete="off" />
            )}
          </Field>
          <Field label={t("email")} required>
            {(props) => (
              <Input {...props} type="email" value={form.email} onChange={update("email")} autoComplete="off" />
            )}
          </Field>
          <Field label={t("phone")} required>
            {(props) => (
              <Input {...props} type="tel" value={form.phone} onChange={update("phone")} placeholder="0911223344" />
            )}
          </Field>
          <Field label={t("initialPassword")} required hint={t("passwordHint", { min: MIN_PASSWORD })}>
            {(props) => (
              <Input
                {...props}
                type="password"
                value={form.password}
                onChange={update("password")}
                autoComplete="new-password"
              />
            )}
          </Field>
          <Field label={t("role")} required>
            {(props) => (
              <Select {...props} value={form.role_id} onChange={update("role_id")}>
                {roles.map((role) => (
                  <option key={role.id} value={role.id}>
                    {tAdmin("roleName", { name: role.name })}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          {error ? <FieldError>{error}</FieldError> : null}
          <DialogFooter>
            <Button
              type="button"
              variant="secondary"
              onClick={() => {
                setOpen(false);
              }}
            >
              {tActions("cancel")}
            </Button>
            <Button type="submit" disabled={create.isPending}>
              {t("create")}
            </Button>
          </DialogFooter>
        </form>
      </Dialog>
    </>
  );
}
