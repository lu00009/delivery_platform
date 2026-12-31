"use client";

import { PageHeader as BasePageHeader } from "@adamago/ui/components/page-header";
import { usePathname } from "next/navigation";
import type { ComponentProps } from "react";

import { activeNavItem } from "@/lib/nav";

import { IconTile } from "./icon-tile";

/** The shared page header with the icon of the section the page belongs to, as in the sidebar. */
export function PageHeader(props: Omit<ComponentProps<typeof BasePageHeader>, "icon">) {
  const section = activeNavItem(usePathname());
  return <BasePageHeader {...props} icon={section ? <IconTile icon={section.icon} tone="primary" size="lg" /> : null} />;
}
