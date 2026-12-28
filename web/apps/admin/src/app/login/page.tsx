import { AuthPage } from "@adamago/ui/app/auth-page";
import { LoginNotice } from "@adamago/ui/app/login-notice";
import { getTranslations } from "next-intl/server";

import { AdminLoginForm } from "./admin-login-form";

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { next, reason } = await searchParams;
  const t = await getTranslations("admin");
  return (
    <AuthPage brand={t("title")} title={t("signInTitle")} subtitle={t("signInSubtitle")}>
      <LoginNotice reason={typeof reason === "string" ? reason : undefined} />
      <AdminLoginForm next={typeof next === "string" ? next : null} />
    </AuthPage>
  );
}
