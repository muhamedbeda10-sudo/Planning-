import { Suspense } from "react";
import type { Metadata, Viewport } from "next";
import { Inter } from "next/font/google";
import "./globals.css";
import { AppNav } from "@/components/AppNav";
import { EmbedLocation } from "@/components/EmbedLocation";
import { EMBED_INIT_SCRIPT } from "@/lib/embed";
import { THEME_INIT_SCRIPT } from "@/components/ThemeToggle";
import { ToastProvider } from "@/components/Toast";

// Production-Control's font (its app/layout.tsx), self-hosted at build time, so both apps read alike (D088)
const inter = Inter({ variable: "--font-sans-latin", subsets: ["latin"], display: "swap" });

export const metadata: Metadata = {
  title: "Cutting Planning · ATC",
  description: "ATC — Transformer steel cutting planning (local)",
  applicationName: "ATC Cutting Planning",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: [
    { media: "(prefers-color-scheme: dark)", color: "#1a1f26" },
    { media: "(prefers-color-scheme: light)", color: "#ffffff" },
  ],
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" dir="ltr" className={`h-full has-side ${inter.variable}`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
        <script dangerouslySetInnerHTML={{ __html: EMBED_INIT_SCRIPT }} />
      </head>
      <body className="min-h-full flex flex-col antialiased">
        <ToastProvider>
          <AppNav />
          <Suspense fallback={null}><EmbedLocation /></Suspense>
          <main className="planning-space flex-1 w-full px-2.5 py-(--main-pad-y) sm:px-4 lg:px-5">{children}</main>
        </ToastProvider>
      </body>
    </html>
  );
}
