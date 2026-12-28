"use client";

import { postAuth } from "@adamago/api-client/next/browser";
import { safeNextPath } from "@adamago/api-client/next/config";
import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { type SubmitEvent, useEffect, useId, useState } from "react";

import { Button } from "../components/button";
import { FieldError } from "../components/field";
import { Input } from "../components/input";
import { Label } from "../components/label";
import { useApiErrorText } from "../lib/use-api-error-toast";
import { GoogleSignInButton } from "./google-sign-in-button";

interface OtpRequestOut {
  expires_in: number;
  resend_after: number;
  /** Only from a testing server (OTP_SHOW_CODE=true): the code, shown on screen. */
  test_code?: string | null;
}

/**
 * Sign-in for the customer and merchant apps: phone + SMS code, or Google.
 * Both post to the app's /api/auth/* route handlers, which set the cookies.
 */
export function PhoneLoginForm({
  next,
  homePath,
  googleClientId,
  onSignedIn,
}: {
  /** `?next=` from the URL; checked to stay on this site. */
  next: string | null;
  homePath: string;
  googleClientId: string;
  /** Instead of navigating to `next`/`homePath` (e.g. a sign-in dialog that stays on the page). */
  onSignedIn?: () => void;
}) {
  const t = useTranslations("auth");
  const locale = useLocale();
  const router = useRouter();
  const queryClient = useQueryClient();
  const errorText = useApiErrorText();
  const phoneId = useId();
  const codeId = useId();
  const errorId = useId();

  const [step, setStep] = useState<"phone" | "code">("phone");
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [resendIn, setResendIn] = useState(0);
  const [testCode, setTestCode] = useState<string | null>(null);

  useEffect(() => {
    if (resendIn <= 0) return;
    const timer = setTimeout(() => {
      setResendIn((s) => s - 1);
    }, 1000);
    return () => {
      clearTimeout(timer);
    };
  }, [resendIn]);

  function signedIn() {
    // Nothing fetched before signing in (another account's, or a guest's) may
    // show for this account: drop it all and refetch what is on screen.
    void queryClient.resetQueries();
    if (onSignedIn) {
      onSignedIn();
      return;
    }
    router.replace(safeNextPath(next, homePath));
    router.refresh();
  }

  async function run(action: () => Promise<void>) {
    setPending(true);
    setError(null);
    try {
      await action();
    } catch (caught) {
      setError(errorText(caught).message);
    } finally {
      setPending(false);
    }
  }

  async function sendCode() {
    const sent = await postAuth<OtpRequestOut>("otp/request", { phone });
    setResendIn(sent.resend_after);
    setTestCode(sent.test_code ?? null);
    setStep("code");
  }

  function onSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (step === "phone") {
      if (!phone.trim()) {
        setError(t("phoneRequired"));
        return;
      }
      void run(sendCode);
    } else {
      if (!/^[0-9]{6}$/.test(code)) {
        setError(t("codeIncomplete"));
        return;
      }
      void run(async () => {
        await postAuth("otp/verify", { phone, code });
        signedIn();
      });
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4" aria-describedby={error ? errorId : undefined}>
        {step === "phone" ? (
          <div className="flex flex-col gap-1.5">
            <Label htmlFor={phoneId}>{t("phoneLabel")}</Label>
            <Input
              id={phoneId}
              type="tel"
              inputMode="tel"
              autoComplete="tel"
              placeholder={t("phoneHint")}
              value={phone}
              aria-invalid={error ? true : undefined}
              onChange={(event) => {
                setPhone(event.target.value);
              }}
            />
          </div>
        ) : (
          <div className="flex flex-col gap-1.5">
            <p className="text-body-sm text-text-secondary">{t("codeSentTo", { phone })}</p>
            {testCode ? (
              <div
                role="status"
                className="flex items-center justify-between gap-2 rounded-input border border-border bg-surface-2 px-3 py-2"
              >
                <span className="text-body-sm tabular-nums">{t("testCode", { code: testCode })}</span>
                <Button
                  type="button"
                  variant="link"
                  onClick={() => {
                    setCode(testCode);
                  }}
                >
                  {t("useTestCode")}
                </Button>
              </div>
            ) : null}
            <Label htmlFor={codeId}>{t("codeLabel")}</Label>
            <Input
              id={codeId}
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={6}
              className="font-display tabular-nums tracking-widest"
              value={code}
              aria-invalid={error ? true : undefined}
              onChange={(event) => {
                setCode(event.target.value.replace(/\D/g, ""));
              }}
            />
          </div>
        )}

        {error ? (
          <FieldError id={errorId}>{error}</FieldError>
        ) : null}

        <Button type="submit" size="lg" disabled={pending}>
          {step === "phone" ? t("sendCode") : t("verify")}
        </Button>

        {step === "code" ? (
          <div className="flex items-center justify-between gap-2">
            <Button
              type="button"
              variant="link"
              onClick={() => {
                setStep("phone");
                setCode("");
                setError(null);
              }}
            >
              {t("changePhone")}
            </Button>
            <Button
              type="button"
              variant="link"
              disabled={pending || resendIn > 0}
              onClick={() => void run(sendCode)}
            >
              {resendIn > 0 ? t("resendIn", { seconds: resendIn }) : t("resend")}
            </Button>
          </div>
        ) : null}
      </form>

      {step === "phone" ? (
        <>
          <div className="flex items-center gap-3 text-caption text-text-secondary">
            <span className="h-px flex-1 bg-border" />
            {t("or")}
            <span className="h-px flex-1 bg-border" />
          </div>
          <GoogleSignInButton
            clientId={googleClientId}
            locale={locale}
            onCredential={(idToken) => {
              void run(async () => {
                await postAuth("google", { id_token: idToken });
                signedIn();
              });
            }}
          />
        </>
      ) : null}
    </div>
  );
}
