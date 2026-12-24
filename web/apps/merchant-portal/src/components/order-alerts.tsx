"use client";

import { Button } from "@adamago/ui/components/button";
import { toast } from "@adamago/ui/components/toaster";
import { BellRing, Volume2 } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useEffect, useState, useSyncExternalStore } from "react";

import {
  type NotificationState,
  notificationState,
  notify,
  onSoundUnlocked,
  playChime,
  requestNotifications,
  soundUnlocked,
  unlockSound,
} from "@/lib/order-alert";
import { useOrderSignals } from "@/lib/realtime";

/** A paid order waiting for the merchant: the realtime signal for "new order". */
export const NEW_ORDER_STATUS = "payment_confirmed";
const REPEAT_MS = 15_000;

function subscribeNothing(): () => void {
  return () => undefined;
}

/**
 * Rings for every new order, on any page, and repeats every 15 s until
 * someone stops it or opens the orders page; a desktop notification shows
 * while the tab is in the background. Sound needs one click on the page
 * first (browser rule), and notifications need permission: the banner asks.
 */
export function OrderAlerts() {
  const t = useTranslations("alerts");
  const router = useRouter();
  const pathname = usePathname();
  const [waiting, setWaiting] = useState<string[]>([]);
  // The server render shows no banner; the browser fills in the real state.
  const soundReady = useSyncExternalStore(onSoundUnlocked, soundUnlocked, () => true);
  const browserPermission = useSyncExternalStore(subscribeNothing, notificationState, () => "unsupported" as const);
  const [answered, setAnswered] = useState<NotificationState | null>(null);
  const permission = answered ?? browserPermission;

  // Seeing the orders page counts as having noticed them.
  const [seenPath, setSeenPath] = useState(pathname);
  if (pathname !== seenPath) {
    setSeenPath(pathname);
    if (pathname === "/orders") setWaiting([]);
  }

  useEffect(() => {
    const unlock = () => {
      unlockSound();
    };
    window.addEventListener("pointerdown", unlock);
    window.addEventListener("keydown", unlock);
    return () => {
      window.removeEventListener("pointerdown", unlock);
      window.removeEventListener("keydown", unlock);
    };
  }, []);

  useOrderSignals((signal) => {
    if (signal.to_status === NEW_ORDER_STATUS) {
      setWaiting((ids) => (ids.includes(signal.order_id) ? ids : [...ids, signal.order_id]));
      playChime();
      notify(t("title", { count: 1 }), t("body", { code: signal.short_code }), signal.order_id);
      toast(t("title", { count: 1 }), {
        description: t("body", { code: signal.short_code }),
        action: {
          label: t("view"),
          onClick: () => {
            router.push("/orders");
          },
        },
      });
    } else if (signal.from_status === NEW_ORDER_STATUS) {
      // Accepted, rejected or cancelled (here or on another device): stop ringing for it.
      setWaiting((ids) => ids.filter((id) => id !== signal.order_id));
    }
  });

  useEffect(() => {
    if (waiting.length === 0) return;
    const timer = setInterval(playChime, REPEAT_MS);
    return () => {
      clearInterval(timer);
    };
  }, [waiting.length]);

  const banners = [];
  if (!soundReady) {
    banners.push(
      <div key="sound" className="flex flex-wrap items-center gap-3 rounded-card border border-warning bg-warning/10 px-4 py-3">
        <Volume2 aria-hidden className="size-5 shrink-0" />
        <p className="flex-1 text-body-sm">{t("soundOff")}</p>
        <Button size="sm" variant="secondary" onClick={unlockSound}>
          {t("soundOn")}
        </Button>
      </div>,
    );
  }
  if (permission === "default") {
    banners.push(
      <div key="notify" className="flex flex-wrap items-center gap-3 rounded-card border border-border bg-surface shadow-card px-4 py-3">
        <BellRing aria-hidden className="size-5 shrink-0" />
        <p className="flex-1 text-body-sm">{t("notificationsAsk")}</p>
        <Button
          size="sm"
          variant="secondary"
          onClick={() => {
            void requestNotifications().then(setAnswered);
          }}
        >
          {t("notificationsAllow")}
        </Button>
      </div>,
    );
  }
  if (waiting.length > 0) {
    banners.push(
      <div key="ringing" role="alert" className="flex flex-wrap items-center gap-3 rounded-card border border-accent bg-accent px-4 text-on-accent py-3">
        <BellRing aria-hidden className="size-5 shrink-0 animate-pulse" />
        <p className="flex-1 text-body-sm font-semibold">{t("title", { count: waiting.length })}</p>
        <Button
          size="sm"
          variant="secondary"
          onClick={() => {
            setWaiting([]);
            router.push("/orders");
          }}
        >
          {t("acknowledge")}
        </Button>
      </div>,
    );
  }
  return banners.length > 0 ? <div className="flex flex-col gap-2">{banners}</div> : null;
}
