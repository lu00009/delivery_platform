import { Info } from "lucide-react";
import { useTranslations } from "next-intl";

/** Why the user landed on the login page (`?reason=` set by the auth proxy). */
export function LoginNotice({ reason }: { reason: string | undefined }) {
  const t = useTranslations("errors");
  const text = reason === "expired" ? t("sessionExpired") : reason === "wrong-app" ? t("wrongApp") : null;
  if (!text) return null;
  return (
    <p role="status" className="flex items-start gap-2 rounded-input bg-surface-2 p-3 text-body-sm text-text">
      <Info aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-info" />
      {text}
    </p>
  );
}
