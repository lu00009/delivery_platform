"use client";

import am from "../../messages/am.json";
import en from "../../messages/en.json";
import om from "../../messages/om.json";

/**
 * Body of every global-error.tsx: the root layout itself failed, so there is
 * no locale or translation provider. Shows the message in all three languages.
 */
export function GlobalErrorPage({ reset }: { reset: () => void }) {
  return (
    <main className="mx-auto flex max-w-md flex-col items-center gap-6 px-4 py-12 text-center">
      {[en, am, om].map((messages, index) => (
        <div key={index} className="flex flex-col gap-1" lang={["en", "am", "om"][index]}>
          <h1 className="font-display text-h2">{messages.states.errorTitle}</h1>
          <p className="text-body text-text-secondary">{messages.errors.unknown}</p>
        </div>
      ))}
      <button
        type="button"
        onClick={reset}
        className="min-h-12 rounded-button bg-action px-4 text-title text-on-action"
      >
        {en.common.retry} · {am.common.retry} · {om.common.retry}
      </button>
    </main>
  );
}
