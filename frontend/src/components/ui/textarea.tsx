import * as React from "react"
import { cn } from "cn"

function Textarea({ className, ...props }: React.ComponentProps<"textarea">) {
  return (
    <textarea
      data-slot="textarea"
      className={cn(
        "glass-inset flex field-sizing-content min-h-24 w-full rounded-[10px] px-3.5 py-3 text-[0.9375rem] leading-relaxed text-ink transition-colors outline-none placeholder:text-muted-foreground focus-visible:border-jade-2 focus-visible:bg-white focus-visible:ring-3 focus-visible:ring-sage/70 disabled:cursor-not-allowed disabled:bg-input/50 disabled:opacity-50 aria-invalid:border-destructive aria-invalid:ring-3 aria-invalid:ring-destructive/20 dark:bg-input/30 dark:disabled:bg-input/80 dark:aria-invalid:border-destructive/50 dark:aria-invalid:ring-destructive/40",
        className
      )}
      {...props}
    />
  )
}

export { Textarea }
