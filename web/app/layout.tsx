import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import { shared } from "@/copy/shared";
import { site } from "@/copy/site";
import "./globals.css";
import { ServiceWorker } from "./service-worker";

export const metadata: Metadata = {
  title: { default: shared.brand, template: `%s | ${shared.brand}` },
  description: site.description,
  manifest: "/manifest.webmanifest",
  icons: { icon: "/icon.svg", apple: "/icon-192.png" },
};

// Thanh trình duyệt không đọc được biến CSS, phải trùng --color-bg.
// `resizes-content`: bàn phím ảo mở ra thì màn học co lại, Bơ và câu Bơ nói vẫn nằm trên bàn phím (Chrome, Firefox).
// eslint-disable-next-line no-restricted-syntax
export const viewport: Viewport = { themeColor: "#fff8ec", width: "device-width", initialScale: 1, viewportFit: "cover", interactiveWidget: "resizes-content" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="vi">
      <body>
        {children}
        <ServiceWorker />
      </body>
    </html>
  );
}
