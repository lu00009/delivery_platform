import { CircleAlert, Inbox, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "../lib/cn";
import { Button } from "./button";

/** Centered icon, one line of title, one of help, one action. */
function StateBody({
  icon: Icon,
  title,
  body,
  footnote,
  action,
}: {
  icon: LucideIcon;
  title: string;
  body?: string;
  footnote?: string | null;
  action?: ReactNode;
}) {
  return (
    <>
      <Icon aria-hidden className="size-6 text-text-secondary" />
      <div className="flex flex-col gap-1">
        <p className="text-body-sm font-medium text-text">{title}</p>
        {body ? <p className="max-w-md text-body-sm text-text-secondary">{body}</p> : null}
        {footnote ? <p className="text-caption font-normal text-text-secondary">{footnote}</p> : null}
      </div>
      {action}
    </>
  );
}

const layout = "flex flex-col items-center gap-3 px-4 py-10 text-center";
const framed = "rounded-card border border-border bg-surface";

/** Nothing to show (yet). Inside a table or a card, set `bare` to drop the frame. */
export function EmptyState({
  title,
  body,
  icon = Inbox,
  action,
  bare = false,
}: {
  title: string;
  body?: string;
  icon?: LucideIcon;
  action?: ReactNode;
  bare?: boolean;
}) {
  return (
    <div className={cn(layout, !bare && framed)}>
      <StateBody icon={icon} title={title} body={body} action={action} />
    </div>
  );
}

/** A first load that failed: the localized message, the reference for support, a retry. */
export function LoadFailed({
  title,
  body,
  reference,
  retryLabel,
  onRetry,
  bare = false,
}: {
  title: string;
  body?: string;
  reference?: string | null;
  retryLabel: string;
  onRetry: () => void;
  bare?: boolean;
}) {
  return (
    <div role="alert" className={cn(layout, !bare && framed)}>
      <StateBody
        icon={CircleAlert}
        title={title}
        body={body}
        footnote={reference}
        action={
          <Button type="button" size="sm" variant="secondary" onClick={onRetry}>
            {retryLabel}
          </Button>
        }
      />
    </div>
  );
}
