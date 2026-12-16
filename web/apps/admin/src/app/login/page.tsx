import { LoginNotice } from "@adamago/ui/app/login-notice";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@adamago/ui/components/card";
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
    <main className="mx-auto flex min-h-dvh w-full max-w-md flex-col justify-center px-4 py-12">
      <Card>
        <CardHeader>
          <CardTitle>{t("signInTitle")}</CardTitle>
          <CardDescription>{t("signInSubtitle")}</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <LoginNotice reason={typeof reason === "string" ? reason : undefined} />
          <AdminLoginForm next={typeof next === "string" ? next : null} />
        </CardContent>
      </Card>
    </main>
  );
}
