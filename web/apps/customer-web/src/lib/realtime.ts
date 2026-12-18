"use client";

import { unwrap } from "@adamago/api-client";
import { useEffect, useRef, useState } from "react";

import { browserApi } from "./browser-api";

/** A server message (backend app/modules/realtime/schemas.py): a signal to reload, or a courier position. */
export interface RealtimeMessage {
  type: "order.updated" | "courier.location" | "offer.new" | "offer.revoked";
  data: Record<string, unknown>;
  event_id: string | null;
  ts: string;
}

export type SocketState = "connecting" | "open" | "closed";

const UNAUTHORIZED = 4401;
const FORBIDDEN = 4403;
const TOO_MANY_CONNECTIONS = 4429;
const MAX_BACKOFF_MS = 30_000;

/**
 * The live order socket. The browser never holds the access token: it asks
 * the API (through this app's /api/backend route, which adds the token) for a
 * one-time ticket and opens `/ws?ticket=…`. Reconnects with backoff, a new
 * ticket each time; `onOpen` runs after every (re)connect so the page reloads
 * what it shows. Callers keep polling while the state is not "open".
 */
export function useRealtime(
  wsBaseUrl: string,
  { onMessage, onOpen, enabled = true }: { onMessage: (message: RealtimeMessage) => void; onOpen?: () => void; enabled?: boolean },
): SocketState {
  const [state, setState] = useState<SocketState>("connecting");
  const handlers = useRef({ onMessage, onOpen });
  useEffect(() => {
    handlers.current = { onMessage, onOpen };
  });

  useEffect(() => {
    if (!enabled) return;
    let socket: WebSocket | null = null;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let attempt = 0;
    let stopped = false;

    function retry(delay: number) {
      if (stopped) return;
      timer = setTimeout(() => void connect(), delay);
    }

    async function connect() {
      let ticket: string;
      try {
        ticket = (await unwrap(browserApi.POST("/api/v1/realtime/tickets"))).ticket;
      } catch {
        setState("closed");
        attempt += 1;
        retry(Math.min(MAX_BACKOFF_MS, 1000 * 2 ** attempt));
        return;
      }
      if (stopped) return;
      socket = new WebSocket(`${wsBaseUrl}/ws?ticket=${encodeURIComponent(ticket)}`);
      socket.onopen = () => {
        attempt = 0;
        setState("open");
        handlers.current.onOpen?.();
      };
      socket.onmessage = (event: MessageEvent<string>) => {
        let message: { type?: string };
        try {
          message = JSON.parse(event.data) as { type?: string };
        } catch {
          return;
        }
        if (message.type === "ping") {
          socket?.send(JSON.stringify({ type: "pong" }));
          return;
        }
        handlers.current.onMessage(message as RealtimeMessage);
      };
      socket.onclose = (event) => {
        setState(event.code === FORBIDDEN ? "closed" : "connecting");
        socket = null;
        if (event.code === FORBIDDEN) return; // suspended: polling shows the error
        attempt += 1;
        const delay =
          event.code === TOO_MANY_CONNECTIONS ? MAX_BACKOFF_MS : event.code === UNAUTHORIZED ? 1000 : Math.min(MAX_BACKOFF_MS, 1000 * 2 ** attempt);
        retry(delay);
      };
    }

    // Not a synchronous setState: connect() first awaits the ticket.
    void connect();
    return () => {
      stopped = true;
      clearTimeout(timer);
      socket?.close(1000);
    };
  }, [wsBaseUrl, enabled]);

  return enabled ? state : "closed";
}
