import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "LAN Guard",
  description: "Private Ethernet status and alarm controls",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
