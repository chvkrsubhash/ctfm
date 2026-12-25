import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import { Shell } from "@/components/shell";
import { SessionProvider } from "@/lib/session";
import "./globals.css";

const text = localFont({ src: "../fonts/archivo.woff2", variable: "--font-text", weight: "100 900", display: "swap", declarations: [{ prop: "font-stretch", value: "62% 125%" }] });
const mono = localFont({ src: "../fonts/mono.woff2", variable: "--font-mono", weight: "300 700", display: "swap", preload: false });

export const metadata: Metadata = {
  title: "Capture the Flag",
  description: "Join a capture the flag event: solve security puzzles with your team, hand in the flags and climb the scoreboard.",
};
export const viewport: Viewport = { themeColor: [{ media: "(prefers-color-scheme: light)", color: "#ffffff" }, { media: "(prefers-color-scheme: dark)", color: "#0c1420" }] };

// Before the first paint, so the page never flashes in the other theme
const theme = `try{var t=localStorage.getItem("theme")}catch(e){}document.documentElement.dataset.theme=t==="dark"||t==="light"?t:matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light"`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${text.variable} ${mono.variable}`} suppressHydrationWarning>
      <head><script dangerouslySetInnerHTML={{ __html: theme }} /></head>
      <body>
        <SessionProvider><Shell>{children}</Shell></SessionProvider>
      </body>
    </html>
  );
}
