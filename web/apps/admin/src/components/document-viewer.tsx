"use client";

import { Button } from "@adamago/ui/components/button";
import { cn } from "@adamago/ui/lib/cn";
import { ExternalLink, FileText } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { formatDateTime } from "@/lib/format";

import { StatusBadge } from "./status-badge";

export interface ViewerDocument<Type extends string> {
  id: string;
  type: Type;
  status: "pending" | "verified";
  created_at: string;
  url: string;
  content_type: string;
}

/**
 * Review documents: a list on the left, a preview of the selected one (image
 * or PDF) on the right. The URLs are presigned and expire after a few
 * minutes: `onRefresh` refetches the detail for fresh ones.
 */
export function DocumentViewer<Type extends string>({
  documents,
  typeLabel,
  onRefresh,
}: {
  documents: ViewerDocument<Type>[];
  typeLabel: (type: Type) => string;
  onRefresh: () => void;
}) {
  const t = useTranslations("documents");
  const tStatus = useTranslations("documentStatus");
  const [selectedId, setSelectedId] = useState<string | null>(documents[0]?.id ?? null);
  const selected = documents.find((d) => d.id === selectedId) ?? documents[0];

  if (!selected) return <p className="text-body-sm text-text-secondary">{t("none")}</p>;

  const isImage = selected.content_type.startsWith("image/");
  const isPdf = selected.content_type === "application/pdf";

  return (
    <div className="grid gap-4 md:grid-cols-[14rem_1fr]">
      <ul className="flex flex-col gap-1" aria-label={t("list")}>
        {documents.map((document) => (
          <li key={document.id}>
            <button
              type="button"
              aria-current={document.id === selected.id ? "true" : undefined}
              className={cn(
                "flex w-full flex-col items-start gap-1 rounded-input border border-transparent px-3 py-2 text-left",
                document.id === selected.id ? "border-border bg-surface-2" : "hover:bg-surface-2",
              )}
              onClick={() => {
                setSelectedId(document.id);
              }}
            >
              <span className="text-body-sm font-semibold">{typeLabel(document.type)}</span>
              <span className="flex items-center gap-2 text-caption text-text-secondary">
                <StatusBadge status={document.status} label={tStatus(document.status)} />
                {formatDateTime(document.created_at)}
              </span>
            </button>
          </li>
        ))}
      </ul>
      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-body-sm font-semibold">{typeLabel(selected.type)}</span>
          <div className="flex gap-2">
            <Button size="sm" variant="ghost" onClick={onRefresh}>
              {t("refreshLinks")}
            </Button>
            <Button size="sm" variant="secondary" asChild>
              <a href={selected.url} target="_blank" rel="noopener noreferrer">
                <ExternalLink aria-hidden />
                {t("open")}
              </a>
            </Button>
          </div>
        </div>
        <div className="flex min-h-96 items-center justify-center overflow-hidden rounded-card border border-border bg-surface-2">
          {isImage ? (
            // Presigned, short-lived URL on the storage host: next/image would cache it.
            // eslint-disable-next-line @next/next/no-img-element
            <img src={selected.url} alt={typeLabel(selected.type)} className="max-h-[36rem] w-full object-contain" />
          ) : isPdf ? (
            <iframe
              key={selected.url}
              src={selected.url}
              title={typeLabel(selected.type)}
              className="h-[36rem] w-full bg-surface"
            />
          ) : (
            <p className="flex items-center gap-2 text-body-sm text-text-secondary">
              <FileText aria-hidden className="size-5" />
              {t("noPreview")}
            </p>
          )}
        </div>
        <p className="text-caption text-text-secondary">{t("linkExpiry")}</p>
      </div>
    </div>
  );
}
