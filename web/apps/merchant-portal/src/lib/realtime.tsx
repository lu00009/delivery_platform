"use client";

import { unwrap } from "@adamago/api-client";
import { useQueryClient } from "@tanstack/react-query";
import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";

import { api } from "./api";

/** An order.updated signal (app/modules/orders/state_machine.py `_event_payload`). */
export interface OrderSignal {
  order_id: string;
  short_code: string;
  merchant_id: string;
  from_status: string | null;
  to_status: string;
}

export type RealtimeStatus = "connecting" | "live" | "offline";

type Listener = (signal: OrderSignal) => void;

interface RealtimeValue {
  status: RealtimeStatus;
  subscribe: (listener: Listener) => () => void;
}

const RealtimeContext = createContext<RealtimeValue | null>(null);

const MAX_BACKOFF_MS = 30_000;
// Close codes of app/modules/realtime/schemas.py.
const FORBIDDEN = 4403;

function isOrderSignal(value: unknown): value is OrderSignal {
  const v = value as Partial<OrderSignal> | null;
  return typeof v?.order_id === "string" && typeof v.to_status === "string";
}

/**
 * One WebSocket to the API for live order signals. The browser cannot read its
 * access token (httpOnly cookie), so each connection first gets a one-time
 * ticket through the app's server. Signals only say "this order changed": the
 * order queries reload, and after every (re)connect everything reloads, since
 * signals may have been missed. Reconnects with backoff.
 */
export function RealtimeProvider({ apiOrigin, children }: { apiOrigin: string; children: ReactNode }) {
  const client = useQueryClient();
  const [status, setStatus] = useState<RealtimeStatus>("connecting");
  const listeners = useRef(new Set<Listener>());

  useEffect(() => {
    let socket: WebSocket | null = null;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let attempt = 0;
    // Read through a function: TypeScript would otherwise assume the flag
    // can't change across an await, but the cleanup may set it meanwhile.
    const life = { stopped: false };
    const isStopped = () => life.stopped;
    const wsOrigin = apiOrigin.replace(/^http/, "ws");

    const scheduleReconnect = () => {
      if (isStopped()) return;
      setStatus("offline");
      const delay = Math.min(MAX_BACKOFF_MS, 1000 * 2 ** attempt) * (0.75 + Math.random() * 0.5);
      attempt += 1;
      timer = setTimeout(() => {
        void connect();
      }, delay);
    };

    const connect = async () => {
      if (isStopped()) return;
      setStatus("connecting");
      let ticket: string;
      try {
        ticket = (await unwrap(api.POST("/api/v1/realtime/ticket"))).ticket;
      } catch {
        scheduleReconnect();
        return;
      }
      if (isStopped()) return;
      socket = new WebSocket(`${wsOrigin}/ws?ticket=${encodeURIComponent(ticket)}`);
      socket.onopen = () => {
        attempt = 0;
        setStatus("live");
        void client.invalidateQueries({ queryKey: ["orders"] });
      };
      socket.onmessage = (event: MessageEvent<string>) => {
        let message: { type?: string; data?: unknown };
        try {
          message = JSON.parse(event.data) as { type?: string; data?: unknown };
        } catch {
          return;
        }
        if (message.type === "ping") {
          socket?.send(JSON.stringify({ type: "pong" }));
        } else if (message.type === "order.updated" && isOrderSignal(message.data)) {
          const signal = message.data;
          void client.invalidateQueries({ queryKey: ["orders"] });
          listeners.current.forEach((listener) => {
            listener(signal);
          });
        }
      };
      socket.onclose = (event) => {
        socket = null;
        if (event.code === FORBIDDEN) {
          life.stopped = true;
          setStatus("offline");
          return;
        }
        scheduleReconnect();
      };
    };

    // Reconnect at once when the network comes back.
    const online = () => {
      if (!socket && !isStopped()) {
        clearTimeout(timer);
        attempt = 0;
        void connect();
      }
    };
    window.addEventListener("online", online);
    void connect();
    return () => {
      life.stopped = true;
      clearTimeout(timer);
      window.removeEventListener("online", online);
      socket?.close(1000);
    };
  }, [apiOrigin, client]);

  const subscribe = useCallback((listener: Listener) => {
    listeners.current.add(listener);
    return () => {
      listeners.current.delete(listener);
    };
  }, []);
  const value = useMemo(() => ({ status, subscribe }), [status, subscribe]);

  return <RealtimeContext.Provider value={value}>{children}</RealtimeContext.Provider>;
}

export function useRealtime(): RealtimeValue {
  const value = useContext(RealtimeContext);
  if (!value) throw new Error("useRealtime outside RealtimeProvider");
  return value;
}

/** Call `listener` for every order signal while mounted. */
export function useOrderSignals(listener: Listener): void {
  const { subscribe } = useRealtime();
  const latest = useRef(listener);
  useEffect(() => {
    latest.current = listener;
  });
  useEffect(
    () =>
      subscribe((signal) => {
        latest.current(signal);
      }),
    [subscribe],
  );
}
