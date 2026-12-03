import type { Metadata, Viewport } from "next";
import "./globals.css";
import { AppNav } from "@/components/AppNav";
import { THEME_INIT_SCRIPT } from "@/components/ThemeToggle";
import { ToastProvider } from "@/components/Toast";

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
    <html lang="en" dir="ltr" className="h-full has-side" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body className="min-h-full flex flex-col antialiased">
        <ToastProvider>
          <AppNav />
          <main className="flex-1 w-full px-2.5 py-3 sm:px-4 sm:py-4 lg:px-5 lg:py-4">{children}</main>
        </ToastProvider>
      </body>
    </html>
  );
}
