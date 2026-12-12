import type { Metadata } from "next";
import "./globals.css";
import "leaflet/dist/leaflet.css";

export const metadata: Metadata = {
  title: "KutumbOS — Family Care & Peace of Mind",
  description:
    "Warm, privacy-first family care companion looking out for aging parents and young children.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-[#FAF8F5] text-[#1F2937] antialiased">
        {children}
      </body>
    </html>
  );
}
