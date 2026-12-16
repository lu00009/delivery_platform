import { getTranslations } from "next-intl/server";

/** Placeholder: the customer features are separate tasks. */
export default async function AccountPage() {
  const t = await getTranslations("customer");
  return (
    <section className="flex flex-col gap-2">
      <h1 className="font-display text-h1">{t("accountTitle")}</h1>
      <p className="text-body text-text-secondary">{t("accountBody")}</p>
    </section>
  );
}
