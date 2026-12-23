/** Zalo, Facebook… mở link bằng trình duyệt riêng, thường không cho dùng micro (§14.4.3). */
export function inAppBrowser(ua = typeof navigator === "undefined" ? "" : navigator.userAgent): "Zalo" | "Facebook" | "Instagram" | "TikTok" | null {
  if (/Zalo/i.test(ua)) return "Zalo";
  if (/FBAN|FBAV|FB_IAB/i.test(ua)) return "Facebook";
  if (/Instagram/i.test(ua)) return "Instagram";
  if (/BytedanceWebview|musical_ly|TikTok/i.test(ua)) return "TikTok";
  return null;
}
