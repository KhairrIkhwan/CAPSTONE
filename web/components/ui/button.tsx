/** Shared button element with visual variants and optional child-slot rendering. */

import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";
// Keep button appearance variants in one place, including disabled and spacing styles.
const buttonVariants = cva(
  "inline-flex shrink-0 items-center justify-center gap-2 font-medium whitespace-nowrap rounded-lg transition-colors disabled:opacity-50 disabled:pointer-events-none",
  {
    variants: {
      variant: {
        default: "bg-primary text-white hover:bg-indigo-700 shadow-xs",
        outline: "border bg-white hover:bg-slate-50",
        ghost: "hover:bg-slate-100",
        danger: "bg-rose-600 hover:bg-rose-700 text-white",
        soft: "bg-indigo-50 text-primary hover:bg-indigo-100",
      },
      size: {
        default: "h-10 px-4",
        sm: "h-9 px-3 text-[13px]",
        icon: "size-9",
      },
    },
    defaultVariants: { variant: "default", size: "default" },
  },
);
export function Button({
  className,
  variant,
  size,
  asChild = false,
  ...props
}: React.ComponentProps<"button"> &
  VariantProps<typeof buttonVariants> & { asChild?: boolean }) {
  // Radix Slot lets links and child elements receive the same button styling and props.
  const Comp = asChild ? Slot : "button";
  return (
    <Comp
      data-slot="button"
      className={cn(buttonVariants({ variant, size, className }))}
      {...props}
    />
  );
}
