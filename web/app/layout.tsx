import type { Metadata, Viewport } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "VekTrade · Canlı Borsa Simülasyonu",
  description: "RoBERTa + GCN-BiLSTM tahmin motoru ile canlı kripto paper trading paneli",
};

export const viewport: Viewport = { themeColor: "#09090b" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="tr">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
