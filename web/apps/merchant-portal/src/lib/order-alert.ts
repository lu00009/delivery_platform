"use client";

// The new-order alert: a chime (Web Audio, so no sound file) and a desktop
// notification. Browsers only let a page play sound after the user has
// interacted with it, so the audio is unlocked by the first click or key.

let context: AudioContext | null = null;
const unlockListeners = new Set<() => void>();

/** Whether sound can play now (the page has had a user interaction). */
export function soundUnlocked(): boolean {
  return context?.state === "running";
}

/** Create or resume the AudioContext; call from a user gesture. */
export function unlockSound(): void {
  if (typeof window === "undefined" || !("AudioContext" in window)) return;
  context ??= new AudioContext();
  if (context.state === "suspended") {
    void context.resume().then(() => {
      unlockListeners.forEach((listener) => {
        listener();
      });
    });
  } else {
    unlockListeners.forEach((listener) => {
      listener();
    });
  }
}

export function onSoundUnlocked(listener: () => void): () => void {
  unlockListeners.add(listener);
  return () => {
    unlockListeners.delete(listener);
  };
}

/** Three rising two-note chimes, about 1.5 s. */
export function playChime(): void {
  if (!context || context.state !== "running") return;
  const start = context.currentTime + 0.05;
  for (let round = 0; round < 3; round += 1) {
    [880, 1318.5].forEach((frequency, note) => {
      if (!context) return;
      const at = start + round * 0.5 + note * 0.18;
      const oscillator = context.createOscillator();
      const gain = context.createGain();
      oscillator.type = "sine";
      oscillator.frequency.value = frequency;
      gain.gain.setValueAtTime(0.0001, at);
      gain.gain.exponentialRampToValueAtTime(0.4, at + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, at + 0.35);
      oscillator.connect(gain).connect(context.destination);
      oscillator.start(at);
      oscillator.stop(at + 0.4);
    });
  }
}

export type NotificationState = NotificationPermission | "unsupported";

export function notificationState(): NotificationState {
  return typeof window !== "undefined" && "Notification" in window ? Notification.permission : "unsupported";
}

/** Ask for notification permission; call from a user gesture. */
export async function requestNotifications(): Promise<NotificationState> {
  if (notificationState() === "unsupported") return "unsupported";
  return Notification.requestPermission();
}

/** A desktop notification while the tab is in the background; clicking it focuses the tab. */
export function notify(title: string, body: string, tag: string): void {
  if (notificationState() !== "granted" || document.visibilityState === "visible") return;
  const notification = new Notification(title, { body, tag, icon: "/favicon.ico" });
  notification.onclick = () => {
    window.focus();
    notification.close();
  };
}
