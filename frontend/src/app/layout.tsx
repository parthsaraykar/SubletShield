import type { Metadata, Viewport } from "next";
import { Inter, Manrope } from "next/font/google";
import "./globals.css";
import { AmbientBackground } from "@/components/site/ambient";
import { SiteFooter, SiteHeader } from "@/components/site/site-chrome";

// Self-hosted at build time by next/font (WOFF2, no runtime request to Google). Both fonts: SIL Open Font License.
const manrope = Manrope({ variable: "--font-manrope", subsets: ["latin"], display: "swap", weight: ["500", "600", "700", "800"] });
const inter = Inter({ variable: "--font-inter", subsets: ["latin"], display: "swap" });

export const metadata: Metadata = {
  metadataBase: new URL("https://subletshield.pages.dev"),
  title: { default: "SubletShield — Home starts with trust", template: "%s · SubletShield" },
  description:
    "Know what you're renting before you send money. SubletShield checks a rental listing against public records, " +
    "HUD rent benchmarks and consumer-safety guidance. An independent student project.",
  openGraph: {
    title: "SubletShield — Home starts with trust",
    description: "Know what you're renting before you send money.",
    images: [{ url: "/brand/og.png", width: 1200, height: 630, alt: "SubletShield — Home starts with trust" }],
  },
  twitter: { card: "summary_large_image", images: ["/brand/og.png"] },
};

export const viewport: Viewport = { width: "device-width", initialScale: 1, themeColor: "#eff3f1" };

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${manrope.variable} ${inter.variable} h-full antialiased`}>
      <body className="flex min-h-full flex-col">
        <AmbientBackground />
        <SiteHeader />
        <main id="main" className="mx-auto w-full max-w-6xl flex-1 px-4 pt-8 sm:px-6 sm:pt-12">
          {children}
        </main>
        <SiteFooter />
      </body>
    </html>
  );
}
