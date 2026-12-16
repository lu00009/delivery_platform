import { LoginNotice } from "@adamago/ui/app/login-notice";
import { PhoneLoginForm } from "@adamago/ui/app/phone-login-form";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@adamago/ui/components/card";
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
    <main className="mx-auto flex min-h-dvh w-full max-w-md flex-col justify-center px-4 py-12">
      <Card>
        <CardHeader>
          <CardTitle>{tAuth("signInTitle")}</CardTitle>
          <CardDescription>{t("signInSubtitle")}</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <LoginNotice reason={typeof reason === "string" ? reason : undefined} />
          <PhoneLoginForm
            next={typeof next === "string" ? next : null}
            homePath={authConfig.homePath}
            googleClientId={env.GOOGLE_CLIENT_ID}
          />
        </CardContent>
      </Card>
    </main>
  );
}
