import { getTranslations } from "next-intl/server";

/** Placeholder: the merchant features are separate tasks. */
export default async function HomePage() {
  const t = await getTranslations("merchant");
  return (
    <section className="flex flex-col gap-2">
      <h1 className="font-display text-h1">{t("homeTitle")}</h1>
      <p className="text-body text-text-secondary">{t("homeBody")}</p>
    </section>
  );
}
