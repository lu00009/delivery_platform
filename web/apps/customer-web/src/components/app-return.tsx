"use client";

import { Button } from "@adamago/ui/components/button";
import { useEffect } from "react";

/** Opens the app at once. Browsers may block that without a tap, so there is a button too. */
export function AppReturn({ link, label }: { link: string; label: string }) {
  useEffect(() => {
    window.location.replace(link);
  }, [link]);

  return (
    <Button asChild>
      <a href={link}>{label}</a>
    </Button>
  );
}
