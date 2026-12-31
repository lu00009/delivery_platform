import { ChevronRight } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

export interface Crumb {
  label: string;
  href: string;
}

/** The parents of a detail page; the page itself is the heading below. */
export function Breadcrumbs({ items, current }: { items: Crumb[]; current: string }) {
  const t = useTranslations("common");
  return (
    <nav aria-label={t("breadcrumb")}>
      <ol className="flex min-w-0 items-center gap-1 text-caption text-text-secondary">
        {items.map((item) => (
          <li key={item.href} className="flex shrink-0 items-center gap-1">
            <Link href={item.href} className="rounded-input hover:text-text hover:underline">
              {item.label}
            </Link>
            <ChevronRight aria-hidden className="size-3" />
          </li>
        ))}
        <li aria-current="page" className="truncate text-text">
          {current}
        </li>
      </ol>
    </nav>
  );
}

/** Title of a dashboard page: breadcrumbs, heading with its status, one line of context, actions. */
export function PageHeader({
  title,
  description,
  breadcrumbs,
  badge,
  icon,
  actions,
}: {
  title: string;
  description?: ReactNode;
  breadcrumbs?: Crumb[];
  /** Next to the title, e.g. the status of an order. */
  badge?: ReactNode;
  /** Before the title: the section's icon. Decorative. */
  icon?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-2">
      {breadcrumbs ? <Breadcrumbs items={breadcrumbs} current={title} /> : null}
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-3">
        <div className="flex min-w-0 items-center gap-3">
          {icon}
          <div className="flex min-w-0 flex-col gap-1">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <h1 className="font-display text-h1">{title}</h1>
              {badge}
            </div>
            {description ? <p className="text-body-sm text-text-secondary">{description}</p> : null}
          </div>
        </div>
        {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
      </div>
    </div>
  );
}
