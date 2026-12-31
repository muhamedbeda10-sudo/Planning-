import { Suspense } from "react";
import type { Metadata, Viewport } from "next";
import "./globals.css";
import { EmbedLocation } from "@/components/EmbedLocation";
import { Frame } from "@/components/frame/Frame";
import { EMBED_INIT_SCRIPT } from "@/lib/embed";
import { THEME_INIT_SCRIPT } from "@/lib/themeInit";

export const metadata: Metadata = {
  title: "Cutting Planning · ATC",
  description: "ATC — Transformer steel cutting planning",
  applicationName: "ATC Cutting Planning",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: [
    { media: "(prefers-color-scheme: dark)", color: "#141414" }, // hadi-ok: the library's own ground, for the browser's bar
    { media: "(prefers-color-scheme: light)", color: "#f7f9f8" }, // hadi-ok: the library's own ground, for the browser's bar
  ],
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" dir="ltr" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
        <script dangerouslySetInnerHTML={{ __html: EMBED_INIT_SCRIPT }} />
      </head>
      <body>
        <Suspense fallback={null}><EmbedLocation /></Suspense>
        <Frame>{children}</Frame>
      </body>
    </html>
  );
}
