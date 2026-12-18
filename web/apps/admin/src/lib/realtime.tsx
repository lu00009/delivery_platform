"use client";

import { unwrap } from "@adamago/api-client";
import { type QueryKey, useQueryClient } from "@tanstack/react-query";
import { createContext, type ReactNode, useContext, useEffect, useRef, useState } from "react";

import { api } from "./api";

/** live: the socket is open. offline: closed or never opened; pages poll instead. */
export type RealtimeState = "connecting" | "live" | "offline";

/** A server signal (see the backend's realtime schemas): it says what changed, never the new state. */
export interface RealtimeMessage {
  type: string;
  data: Record<string, unknown>;
}

type Listener = (message: RealtimeMessage) => void;

/** Sent to listeners after a reconnection: signals may have been missed meanwhile. */
export const RECONNECTED = "connection.open";

/** Pages poll at this interval while the socket is not open. */
export const POLL_FALLBACK_MS = 15_000;

const MIN_BACKOFF_MS = 1_000;
const MAX_BACKOFF_MS = 30_000;
/** Close codes after which reconnecting cannot help (4403: account suspended). */
const FINAL_CLOSE_CODES = new Set([4403]);

interface Realtime {
  state: RealtimeState;
  subscribe: (listener: Listener) => () => void;
}

const RealtimeContext = createContext<Realtime>({ state: "offline", subscribe: () => () => undefined });

function backoff(attempt: number): number {
  const ceiling = Math.min(MAX_BACKOFF_MS, MIN_BACKOFF_MS * 2 ** attempt);
  return ceiling / 2 + Math.random() * (ceiling / 2);
}

/**
 * One WebSocket for the admin's tab, opened with a single-use ticket (the
 * access token is in an httpOnly cookie the page cannot read): answers pings,
 * reconnects with backoff, and tells pages when to poll instead.
 */
export function RealtimeProvider({
  wsOrigin,
  enabled,
  children,
}: {
  /** ws(s):// origin of the API. */
  wsOrigin: string;
  /** False for admins without orders.view: the admin topic carries order signals only. */
  enabled: boolean;
  children: ReactNode;
}) {
  const [state, setState] = useState<RealtimeState>(enabled ? "connecting" : "offline");
  const listeners = useRef(new Set<Listener>());

  useEffect(() => {
    if (!enabled) return;
    let stopped = false;
    let socket: WebSocket | null = null;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let attempt = 0;
    let opened = false;

    function emit(message: RealtimeMessage) {
      for (const listener of listeners.current) listener(message);
    }

    function retry() {
      if (stopped) return;
      setState("offline");
      timer = setTimeout(() => void connect(), backoff(attempt));
      attempt += 1;
    }

    async function connect() {
      if (stopped) return;
      let ticket: string;
      try {
        ({ ticket } = await unwrap(api.POST("/api/v1/realtime/ticket")));
      } catch {
        retry();
        return;
      }
      // The effect may have been cleaned up while the ticket was on its way.
      // eslint-disable-next-line @typescript-eslint/no-unnecessary-condition -- set by the cleanup closure
      if (stopped) return;
      const ws = new WebSocket(`${wsOrigin}/ws?ticket=${encodeURIComponent(ticket)}`);
      socket = ws;
      ws.onopen = () => {
        attempt = 0;
        setState("live");
        if (opened) emit({ type: RECONNECTED, data: {} });
        opened = true;
      };
      ws.onmessage = (event: MessageEvent<unknown>) => {
        if (typeof event.data !== "string") return;
        let message: unknown;
        try {
          message = JSON.parse(event.data);
        } catch {
          return;
        }
        if (typeof message !== "object" || message === null || !("type" in message)) return;
        const { type, data } = message as { type: unknown; data?: unknown };
        if (typeof type !== "string") return;
        if (type === "ping") {
          ws.send(JSON.stringify({ type: "pong" }));
          return;
        }
        emit({ type, data: typeof data === "object" && data !== null ? (data as Record<string, unknown>) : {} });
      };
      ws.onclose = (event) => {
        if (socket !== ws) return;
        socket = null;
        if (FINAL_CLOSE_CODES.has(event.code)) {
          setState("offline");
          return;
        }
        retry();
      };
    }

    void connect();
    return () => {
      stopped = true;
      clearTimeout(timer);
      socket?.close(1000);
      socket = null;
    };
  }, [enabled, wsOrigin]);

  const [subscribe] = useState(() => (listener: Listener) => {
    listeners.current.add(listener);
    return () => {
      listeners.current.delete(listener);
    };
  });

  return <RealtimeContext value={{ state, subscribe }}>{children}</RealtimeContext>;
}

export function useRealtimeState(): RealtimeState {
  return useContext(RealtimeContext).state;
}

/** refetchInterval for live data: none while the socket is open, polling otherwise. */
export function usePollingFallback(): number | false {
  return useRealtimeState() === "live" ? false : POLL_FALLBACK_MS;
}

/**
 * Refetch the queries under `queryKey` when one of `types` arrives (and after
 * a reconnection). Bursts are coalesced into one refetch per `delayMs`.
 */
export function useInvalidateOn(types: readonly string[], queryKey: QueryKey, delayMs = 1_000): void {
  const { subscribe } = useContext(RealtimeContext);
  const client = useQueryClient();
  const typesKey = types.join(",");
  const keyJson = JSON.stringify(queryKey);

  useEffect(() => {
    const wanted = new Set([...typesKey.split(","), RECONNECTED]);
    const key = JSON.parse(keyJson) as QueryKey;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const unsubscribe = subscribe((message) => {
      if (!wanted.has(message.type) || timer !== undefined) return;
      timer = setTimeout(() => {
        timer = undefined;
        void client.invalidateQueries({ queryKey: key });
      }, delayMs);
    });
    return () => {
      unsubscribe();
      clearTimeout(timer);
    };
  }, [subscribe, client, typesKey, keyJson, delayMs]);
}
