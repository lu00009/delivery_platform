"use client";

import { ErrorState } from "@adamago/ui/app/error-state";

export default function Error(props: { error: Error & { digest?: string }; reset: () => void }) {
  return <ErrorState {...props} />;
}
