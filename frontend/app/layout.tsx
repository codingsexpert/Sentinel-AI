import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import "./globals.css";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter" });
const mono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-mono" });

export const metadata: Metadata = {
  title: "SentinelAI — Evidence-First Video Intelligence",
  description:
    "Evidence-first video intelligence and incident triage platform with smart motion filtering, hybrid policy search, and verified citations.",
};

// Tiny zero-flash theme initializer (defaults to Light mode unless user picked Dark)
const THEME_INIT_SCRIPT = `
try {
  if (localStorage.getItem('sentinelai-theme') === 'dark') {
    document.documentElement.classList.add('dark');
  } else {
    document.documentElement.classList.remove('dark');
  }
} catch (_) {}
`;

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`${inter.variable} ${mono.variable}`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body className="font-sans min-h-screen">{children}</body>
    </html>
  );
}
