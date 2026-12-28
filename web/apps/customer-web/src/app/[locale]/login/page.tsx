import { AuthPage } from "@adamago/ui/app/auth-page";
import { LanguageSwitcher } from "@adamago/ui/app/language-switcher";
import { LoginNotice } from "@adamago/ui/app/login-notice";
import { getTranslations } from "next-intl/server";

import { HeroPictures } from "@/components/hero-pictures";
import { LoginPageForm } from "@/components/login-page-form";
import { env } from "@/env";

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { next, reason } = await searchParams;
  const t = await getTranslations("customer");
  const tAuth = await getTranslations("auth");
  return (
    <AuthPage
      brand={t("title")}
      title={tAuth("signInTitle")}
      subtitle={tAuth("signInSubtitle")}
      footer={<LanguageSwitcher />}
      brandHref="/"
      aside={
        <>
          <HeroPictures />
          <p className="max-w-sm text-balance text-center font-display text-h1">{t("tagline")}</p>
        </>
      }
    >
      <LoginNotice reason={typeof reason === "string" ? reason : undefined} />
      <LoginPageForm next={typeof next === "string" ? next : null} googleClientId={env.GOOGLE_CLIENT_ID} />
    </AuthPage>
  );
}
