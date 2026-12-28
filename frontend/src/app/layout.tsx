import type { Metadata } from "next";
import { headers } from "next/headers";
import { Inter } from "next/font/google";
import "./globals.css";
import { Providers } from "@/components/layout/Providers";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-sans",
  display: "swap",
});

export const metadata: Metadata = {
  title: "MediNexus AI — Connected healthcare platform",
  description: "Doctor appointments, hospital discovery, medical records and AI-assisted decision support in one connected platform.",
  openGraph: { title: "MediNexus AI", description: "Your Health. Our Intelligence. A Better Tomorrow." },
};

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  // Reading x-nonce header ensures SSR applies per-request CSP nonces to hydration scripts.
  await headers();
  return (
    <html lang="en" className={inter.variable}>
      <body className={inter.className}>
        <Providers>
          {children}
        </Providers>
      </body>
    </html>
  );
}
