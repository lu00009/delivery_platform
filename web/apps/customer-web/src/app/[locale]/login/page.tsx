import { LoginNotice } from "@adamago/ui/app/login-notice";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@adamago/ui/components/card";
import { getTranslations } from "next-intl/server";

import { LoginPageForm } from "@/components/login-page-form";
import { env } from "@/env";

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { next, reason } = await searchParams;
  const tAuth = await getTranslations("auth");
  return (
    <main className="mx-auto flex min-h-dvh w-full max-w-md flex-col justify-center px-4 py-12">
      <Card>
        <CardHeader>
          <CardTitle>{tAuth("signInTitle")}</CardTitle>
          <CardDescription>{tAuth("signInSubtitle")}</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <LoginNotice reason={typeof reason === "string" ? reason : undefined} />
          <LoginPageForm next={typeof next === "string" ? next : null} googleClientId={env.GOOGLE_CLIENT_ID} />
        </CardContent>
      </Card>
    </main>
  );
}
