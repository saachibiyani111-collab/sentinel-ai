import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Sentinel AI · Pune air quality",
  description:
    "Modeled ward-level air quality for Pune on the CPCB scale, with intervention scenarios, enforcement priorities and health advisories in English and Marathi.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="min-h-full flex flex-col">{children}</body>
    </html>
  );
}
