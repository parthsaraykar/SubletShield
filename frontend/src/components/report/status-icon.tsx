import type { StatusIconName } from "@/lib/presentation";

/** Shape-coded status icons (distinct silhouettes, so status never depends on colour alone). */
export function StatusIcon({ name, size = 16 }: { name: StatusIconName; size?: number }) {
  const common = { width: size, height: size, viewBox: "0 0 20 20", fill: "none", "aria-hidden": true as const };
  const s = { stroke: "currentColor", strokeWidth: 1.8, strokeLinecap: "round" as const, strokeLinejoin: "round" as const };
  switch (name) {
    case "check":
      return (<svg {...common}><circle cx="10" cy="10" r="8" {...s} /><path d="m6.5 10.2 2.3 2.3 4.7-4.9" {...s} /></svg>);
    case "alert":
      return (<svg {...common}><path d="M10 2.8 18 16.6H2Z" {...s} /><path d="M10 8v3.6M10 14.2v.1" {...s} /></svg>);
    case "stop":
      return (<svg {...common}><path d="M6.7 2.5h6.6l4.7 4.7v6.6l-4.7 4.7H6.7L2 13.8V7.2Z" {...s} /><path d="m7.4 7.4 5.2 5.2m0-5.2-5.2 5.2" {...s} /></svg>);
    case "question":
      return (<svg {...common}><circle cx="10" cy="10" r="8" {...s} strokeDasharray="2.6 2.2" /><path d="M7.9 7.7a2.2 2.2 0 1 1 3 2.1c-.6.3-.9.7-.9 1.3v.4M10 14.1v.1" {...s} /></svg>);
    default:
      return (<svg {...common}><circle cx="10" cy="10" r="8" {...s} strokeDasharray="2.6 2.2" /><path d="M6.8 10h6.4" {...s} /></svg>);
  }
}
