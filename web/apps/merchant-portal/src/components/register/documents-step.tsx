"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { useMutation } from "@tanstack/react-query";
import { CheckCircle2, FileText } from "lucide-react";
import { useTranslations } from "next-intl";

import { UploadButton } from "@/components/upload-button";
import { api } from "@/lib/api";
import { useErrorToast } from "@/lib/errors";
import { useFormat } from "@/lib/format";
import type { OwnerMerchant } from "@/lib/merchant";

type DocumentType = Schemas["MerchantDocumentType"];

/** Document types to offer, and which licence the review needs (app/modules/merchants/service.py). */
export function documentTypes(category: Schemas["MerchantCategory"]): { type: DocumentType; required: boolean }[] {
  return category === "pharmacy"
    ? [
        { type: "pharmacy_license", required: true },
        { type: "business_license", required: false },
        { type: "tin_certificate", required: false },
        { type: "id_card", required: false },
      ]
    : [
        { type: "business_license", required: true },
        { type: "tin_certificate", required: false },
        { type: "id_card", required: false },
      ];
}

/** Whether the documents attached satisfy the licence rule. */
export function hasRequiredLicence(merchant: OwnerMerchant): boolean {
  const attached = new Set(merchant.documents.map((d) => d.type));
  return merchant.category === "pharmacy"
    ? attached.has("pharmacy_license")
    : attached.has("business_license") || attached.has("pharmacy_license");
}

/** Upload licences and IDs (PDF or photo) with progress; each is attached when its upload finishes. */
export function DocumentsStep({
  merchant,
  refresh,
  onDone,
}: {
  merchant: OwnerMerchant;
  refresh: () => Promise<void>;
  onDone: () => void;
}) {
  const t = useTranslations("register");
  const td = useTranslations("documents");
  const format = useFormat();
  const showError = useErrorToast();
  const attach = useMutation({
    mutationFn: (body: Schemas["app__modules__merchants__schemas__DocumentIn"]) =>
      unwrap(
        api.POST("/api/v1/merchants/{merchant_id}/documents", { params: { path: { merchant_id: merchant.id } }, body }),
      ),
    meta: { silent: true },
    onError: showError,
    onSuccess: refresh,
  });
  const editable = merchant.status === "draft" || merchant.status === "rejected";
  const ready = hasRequiredLicence(merchant);

  return (
    <div className="flex flex-col gap-4">
      <h2 className="font-display text-h2">{t("steps.documents")}</h2>
      <p className="text-body-sm text-text-secondary">{td("hint")}</p>
      <ul className="flex flex-col gap-3">
        {documentTypes(merchant.category).map(({ type, required }) => {
          const attached = merchant.documents.filter((d) => d.type === type);
          return (
            <li key={type} className="flex flex-col gap-3 rounded-card border border-border p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="flex items-center gap-2 text-title">
                  <FileText aria-hidden className="size-5" />
                  {td(`types.${type}`)}
                  <span className="text-caption text-text-secondary">{required ? td("required") : td("optional")}</span>
                </span>
                {attached.length > 0 ? (
                  <span className="flex items-center gap-1 text-body-sm text-success">
                    <CheckCircle2 aria-hidden className="size-4" />
                    {td("attached", { count: attached.length })}
                  </span>
                ) : null}
              </div>
              {attached.map((document) => (
                <p key={document.id} className="text-caption text-text-secondary">
                  {td("uploadedAt", { date: format.dateTime(document.created_at) })} · {td(`status.${document.status}`)}
                </p>
              ))}
              {editable ? (
                <UploadButton
                  purpose="merchant_doc"
                  allowPdf
                  label={attached.length > 0 ? td("uploadAnother") : td("upload")}
                  onUploaded={(upload) => attach.mutateAsync({ type, object_key: upload.objectKey })}
                />
              ) : null}
            </li>
          );
        })}
      </ul>
      {!ready ? <p className="text-body-sm text-text-secondary">{td("licenceNeeded")}</p> : null}
      <div className="flex justify-end">
        <Button type="button" onClick={onDone} disabled={!ready}>
          {t("continue")}
        </Button>
      </div>
    </div>
  );
}
