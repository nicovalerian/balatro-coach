import * as React from "react";
import { cva } from "class-variance-authority";

import { cn } from "@/lib/utils";

// shadcn/ui Badge (MIT), narrowed to the three chip tones the run summary uses.
const badgeVariants = cva(
  "inline-flex h-7 shrink-0 items-center whitespace-nowrap rounded-sm border px-2 text-[12px] leading-none",
  {
    variants: {
      tone: {
        default: "border-line bg-paper-3 text-ink",
        gold: "border-amber/50 bg-amber-soft text-amber",
        red: "border-bad/50 bg-bad-soft text-bad",
      },
    },
    defaultVariants: { tone: "default" },
  }
);

function Badge({ className, tone, ...props }) {
  return <span className={cn(badgeVariants({ tone }), className)} {...props} />;
}

export { Badge, badgeVariants };
