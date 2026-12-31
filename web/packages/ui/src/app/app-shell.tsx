"use client";

import { type LucideIcon, Menu, X } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useTranslations } from "next-intl";
import { type ReactNode, useEffect, useRef, useState } from "react";

import { IconButton } from "../components/icon-button";
import { cn } from "../lib/cn";

export interface ShellNavItem {
  href: string;
  label: string;
  icon: LucideIcon;
  active: boolean;
}

export interface ShellNavGroup {
  /** Omit for the first, untitled group. */
  label?: string;
  items: ShellNavItem[];
}

interface AppShellProps {
  /** The app's name, at the top of the sidebar. */
  brand: string;
  /** Before the name: the app's mark. Decorative. */
  brandMark?: ReactNode;
  /** The current page in the menu: gray, or green for a sidebar that stands out more. */
  activeTone?: "neutral" | "primary";
  /** The accessible name of the navigation. */
  navLabel: string;
  nav: ShellNavGroup[];
  /** Under the app's name, e.g. which store this is. */
  navHeader?: ReactNode;
  /** Left side of the top bar. */
  toolbar?: ReactNode;
  /** Account, language, theme, sign out: right side of the top bar, on small screens in the drawer. */
  controls?: ReactNode;
  children: ReactNode;
}

/**
 * The frame of the signed-in dashboards: a fixed sidebar and a slim top bar.
 * On phones and small tablets the sidebar is a drawer behind the menu button.
 */
export function AppShell({
  brand,
  brandMark,
  activeTone = "neutral",
  navLabel,
  nav,
  navHeader,
  toolbar,
  controls,
  children,
}: AppShellProps) {
  const t = useTranslations("common");
  const pathname = usePathname();
  const drawer = useRef<HTMLDialogElement>(null);
  // Which page the drawer was opened on: following a link closes it.
  const [openOn, setOpenOn] = useState<string | null>(null);
  const isOpen = openOn === pathname;

  useEffect(() => {
    const element = drawer.current;
    if (!element) return;
    if (isOpen && !element.open) element.showModal();
    if (!isOpen && element.open) element.close();
  }, [isOpen]);

  function close() {
    setOpenOn(null);
  }

  const heading = (
    <div className="flex min-w-0 items-center gap-2.5">
      {brandMark}
      <div className="flex min-w-0 flex-col">
        <span className="truncate font-display text-label">{brand}</span>
        {navHeader}
      </div>
    </div>
  );
  const hasNav = nav.some((group) => group.items.length > 0);

  return (
    <div className="flex min-h-dvh">
      {hasNav ? (
        <aside className="sticky top-0 hidden h-dvh w-60 shrink-0 flex-col border-r border-border bg-surface lg:flex">
          <div className="flex min-h-14 items-center border-b border-border px-4 py-2">{heading}</div>
          <ShellNav label={navLabel} groups={nav} activeTone={activeTone} />
        </aside>
      ) : null}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex min-h-14 flex-wrap items-center gap-x-3 gap-y-1 border-b border-border bg-surface px-4 py-1.5 lg:px-6">
          {hasNav ? (
            <span className="lg:hidden">
              <IconButton
                label={t("openMenu")}
                className="-ml-2"
                aria-expanded={isOpen}
                onClick={() => {
                  setOpenOn(pathname);
                }}
              >
                <Menu aria-hidden />
              </IconButton>
            </span>
          ) : (
            <span className="font-display text-label">{brand}</span>
          )}
          {toolbar ?? (hasNav ? <span className="font-display text-label lg:hidden">{brand}</span> : null)}
          <div className={cn("ml-auto items-center gap-2", hasNav ? "hidden lg:flex" : "flex")}>{controls}</div>
        </header>
        <main className="mx-auto flex w-full max-w-7xl flex-1 flex-col gap-5 px-4 py-5 lg:px-6">{children}</main>
      </div>
      <dialog
        ref={drawer}
        aria-label={navLabel}
        onClose={close}
        onClick={(event) => {
          if (event.target === drawer.current) close(); // the backdrop
        }}
        className="m-0 h-dvh max-h-none w-72 max-w-[85vw] border-0 border-r border-border bg-surface p-0 text-text shadow-float backdrop:bg-black/40 lg:hidden"
      >
        {isOpen ? (
          <div className="flex h-full flex-col">
            <div className="flex min-h-14 items-center justify-between gap-2 border-b border-border px-4 py-2">
              {heading}
              <IconButton label={t("close")} onClick={close}>
                <X aria-hidden />
              </IconButton>
            </div>
            <ShellNav label={navLabel} groups={nav} activeTone={activeTone} onNavigate={close} />
            {controls ? (
              <div className="flex flex-wrap items-center gap-2 border-t border-border px-4 py-3">{controls}</div>
            ) : null}
          </div>
        ) : null}
      </dialog>
    </div>
  );
}

function ShellNav({
  label,
  groups,
  activeTone,
  onNavigate,
}: {
  label: string;
  groups: ShellNavGroup[];
  activeTone: "neutral" | "primary";
  onNavigate?: () => void;
}) {
  const activeClass =
    activeTone === "primary" ? "bg-primary/15 font-semibold text-on-primary-soft" : "bg-surface-2 font-medium text-text";
  return (
    <nav aria-label={label} className="flex flex-1 flex-col gap-4 overflow-y-auto px-2 py-3">
      {groups
        .filter((group) => group.items.length > 0)
        .map((group, index) => (
          <div key={group.label ?? index} className="flex flex-col gap-0.5">
            {group.label ? <p className="px-2 pb-1 text-caption text-text-secondary">{group.label}</p> : null}
            <ul className="flex flex-col gap-0.5">
              {group.items.map((item) => (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    aria-current={item.active ? "page" : undefined}
                    onClick={onNavigate}
                    className={cn(
                      "flex min-h-control-sm items-center gap-2.5 rounded-input px-2 text-body-sm transition-colors focus-visible:-outline-offset-2",
                      item.active ? activeClass : "text-text-secondary hover:bg-bg hover:text-text",
                    )}
                  >
                    <item.icon aria-hidden className={cn("size-4 shrink-0", item.active && "text-action")} />
                    <span className="truncate">{item.label}</span>
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        ))}
    </nav>
  );
}
