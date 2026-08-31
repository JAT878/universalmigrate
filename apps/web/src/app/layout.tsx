import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "UniversalMigrate",
  description: "Secure, lightweight relational database migration platform",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
