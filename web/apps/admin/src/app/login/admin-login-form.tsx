"use client";

import { postAuth } from "@adamago/api-client/next/browser";
import { safeNextPath } from "@adamago/api-client/next/config";
import { Button } from "@adamago/ui/components/button";
import { FieldError } from "@adamago/ui/components/field";
import { Input } from "@adamago/ui/components/input";
import { Label } from "@adamago/ui/components/label";
import { useApiErrorText } from "@adamago/ui/lib/use-api-error-toast";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { type SubmitEvent, useId, useState } from "react";

/** Email + password only: admins never sign in with a phone code or Google. */
export function AdminLoginForm({ next }: { next: string | null }) {
  const t = useTranslations("admin");
  const router = useRouter();
  const errorText = useApiErrorText({ serverMessageFallback: true });
  const emailId = useId();
  const passwordId = useId();
  const errorId = useId();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function onSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!email.trim() || !password) {
      setError(t("fieldsRequired"));
      return;
    }
    setPending(true);
    setError(null);
    postAuth("login", { email: email.trim(), password })
      .then(() => {
        router.replace(safeNextPath(next, "/"));
        router.refresh();
      })
      .catch((caught: unknown) => {
        setError(errorText(caught).message);
        setPending(false);
      });
  }

  return (
    <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4" aria-describedby={error ? errorId : undefined}>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor={emailId}>{t("emailLabel")}</Label>
        <Input
          id={emailId}
          type="email"
          autoComplete="username"
          value={email}
          aria-invalid={error ? true : undefined}
          onChange={(event) => {
            setEmail(event.target.value);
          }}
        />
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor={passwordId}>{t("passwordLabel")}</Label>
        <Input
          id={passwordId}
          type="password"
          autoComplete="current-password"
          value={password}
          aria-invalid={error ? true : undefined}
          onChange={(event) => {
            setPassword(event.target.value);
          }}
        />
      </div>
      {error ? (
        <FieldError id={errorId}>{error}</FieldError>
      ) : null}
      <Button type="submit" size="lg" disabled={pending}>
        {t("signIn")}
      </Button>
    </form>
  );
}
