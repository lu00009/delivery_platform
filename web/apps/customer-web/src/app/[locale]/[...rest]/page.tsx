import { notFound } from "next/navigation";

/** Any other path: the [locale] layout's not-found page. */
export default function CatchAll() {
  notFound();
}
