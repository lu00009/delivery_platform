import { cn } from "@adamago/ui/lib/cn";
import { ItemIcon } from "@adamago/ui/components/item-icon";

const PICTURES = [
  { key: "injera-combo", size: 208, className: "left-[28%] top-[14%]" },
  { key: "burger", size: 128, className: "left-0 top-[2%]" },
  { key: "juice", size: 104, className: "right-[2%] top-0" },
  { key: "bakery-bread", size: 96, className: "bottom-[4%] left-[6%]" },
  { key: "vegetables", size: 128, className: "bottom-0 right-0" },
] as const;

/** Decoration for the home banner and the sign-in page: what the shop delivers. */
export function HeroPictures({ className }: { className?: string }) {
  return (
    <div className={cn("relative h-64 w-96", className)} aria-hidden>
      {PICTURES.map((picture) => (
        <span key={picture.key} className={cn("absolute", picture.className)}>
          <ItemIcon iconKey={picture.key} size={picture.size} className="!bg-transparent" />
        </span>
      ))}
    </div>
  );
}
