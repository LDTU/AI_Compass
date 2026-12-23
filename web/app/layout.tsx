import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import "./globals.css";
import { ServiceWorker } from "./service-worker";

export const metadata: Metadata = {
  title: { default: "Học Trò AI", template: "%s | Học Trò AI" },
  description: "Bé lớp 4 dạy phân số cho Bơ, bắt lỗi khi Bơ nói sai và tự kiểm chứng câu trả lời.",
  manifest: "/manifest.webmanifest",
  icons: { icon: "/icon.svg", apple: "/icon-192.png" },
};

// Thanh trình duyệt không đọc được biến CSS, phải trùng --color-bg
// eslint-disable-next-line no-restricted-syntax
export const viewport: Viewport = { themeColor: "#fff8ec", width: "device-width", initialScale: 1, viewportFit: "cover" };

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
