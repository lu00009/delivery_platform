import { AuthPage } from "@adamago/ui/app/auth-page";
import { LanguageSwitcher } from "@adamago/ui/app/language-switcher";
import { LoginNotice } from "@adamago/ui/app/login-notice";
import { PhoneLoginForm } from "@adamago/ui/app/phone-login-form";
import { getTranslations } from "next-intl/server";

import { env } from "@/env";
import { authConfig } from "@/lib/auth";

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { next, reason } = await searchParams;
  const tAuth = await getTranslations("auth");
  const t = await getTranslations("merchant");
  return (
    <AuthPage brand={t("title")} title={tAuth("signInTitle")} subtitle={t("signInSubtitle")} footer={<LanguageSwitcher />}>
      <LoginNotice reason={typeof reason === "string" ? reason : undefined} />
      <PhoneLoginForm
        next={typeof next === "string" ? next : null}
        homePath={authConfig.homePath}
        googleClientId={env.GOOGLE_CLIENT_ID}
      />
    </AuthPage>
  );
}
