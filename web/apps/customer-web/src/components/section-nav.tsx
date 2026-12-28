"use client";

import { cn } from "@adamago/ui/lib/cn";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import { CONTAINER } from "./container";

export function sectionAnchor(id: string): string {
  return `menu-${id}`;
}

/** The store's menu sections, sticky under the header; marks the one being read. */
export function SectionNav({ sections }: { sections: { id: string; name: string }[] }) {
  const t = useTranslations("shop");
  const [current, setCurrent] = useState(sections[0]?.id);
  const list = useRef<HTMLUListElement>(null);

  useEffect(() => {
    const targets = sections.flatMap((s) => document.getElementById(sectionAnchor(s.id)) ?? []);
    const visible = new Set<string>();
    // Only the band under the sticky bars counts, so one section at a time is "being read".
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) visible.add(entry.target.id);
          else visible.delete(entry.target.id);
        }
        const first = sections.find((s) => visible.has(sectionAnchor(s.id)));
        if (first) setCurrent(first.id);
      },
      { rootMargin: "-130px 0px -65% 0px" },
    );
    targets.forEach((target) => {
      observer.observe(target);
    });
    return () => {
      observer.disconnect();
    };
  }, [sections]);

  // Keep the marked section in view in the bar itself, without moving the page.
  useEffect(() => {
    const bar = list.current;
    const item = bar?.querySelector<HTMLElement>("[aria-current]");
    if (bar && item) bar.scrollTo({ left: item.offsetLeft - bar.clientWidth / 2 + item.clientWidth / 2 });
  }, [current]);

  return (
    <nav aria-label={t("menuSections")} className="sticky top-16 z-[5] border-b border-border bg-bg">
      <ul ref={list} className={cn(CONTAINER, "relative flex gap-6 overflow-x-auto overflow-y-hidden [scrollbar-width:none]")}>
        {sections.map((section) => (
          <li key={section.id} className="shrink-0">
            <a
              href={`#${sectionAnchor(section.id)}`}
              aria-current={current === section.id ? "true" : undefined}
              className={cn(
                "flex h-12 items-center whitespace-nowrap border-b-2 text-label transition-colors focus-visible:-outline-offset-2",
                current === section.id
                  ? "border-action text-text"
                  : "border-transparent text-text-secondary hover:text-text",
              )}
            >
              {section.name}
            </a>
          </li>
        ))}
      </ul>
    </nav>
  );
}
