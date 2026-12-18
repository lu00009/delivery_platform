import { LanguageSwitcher } from "@adamago/ui/app/language-switcher";
import { Button } from "@adamago/ui/components/button";
import Link from "next/link";
import { getTranslations } from "next-intl/server";

import { getSession } from "@/lib/server-auth";

/** Public landing page placeholder; browsing arrives with the catalog task. */
export default async function HomePage() {
  const t = await getTranslations("customer");
  const session = await getSession();
  return (
    <main className="mx-auto flex min-h-dvh w-full max-w-md flex-col items-center justify-center gap-6 px-4 py-12 text-center">
      <h1 className="font-display text-h1 text-brand-pressed">{t("title")}</h1>
      <p className="text-body text-text-secondary">{t("tagline")}</p>
      <Button asChild>
        <Link href={session ? "/account" : "/login"}>{session ? t("myAccount") : t("signIn")}</Link>
      </Button>
      <LanguageSwitcher />
    </main>
  );
}
