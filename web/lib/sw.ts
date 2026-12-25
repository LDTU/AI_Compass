/// <reference lib="webworker" />
import { CacheFirst, ExpirationPlugin, Serwist, type PrecacheEntry } from "serwist";

declare const self: ServiceWorkerGlobalScope & { __SW_MANIFEST: (PrecacheEntry | string)[] | undefined };

// Chỉ giữ vỏ ứng dụng và tiếng dựng sẵn. Không cache API: dữ liệu của bé không nằm lại trên máy dùng chung.
new Serwist({
  precacheEntries: self.__SW_MANIFEST,
  precacheOptions: { cleanURLs: false, ignoreURLParametersMatching: [/^(student|bai)$/] },
  skipWaiting: true,
  clientsClaim: true,
  navigationPreload: false,
  runtimeCaching: [
    {
      matcher: ({ url, sameOrigin }) => sameOrigin && url.pathname.startsWith("/audio/") && url.pathname.endsWith(".mp3"),
      handler: new CacheFirst({ cacheName: "audio-v1", plugins: [new ExpirationPlugin({ maxEntries: 300 })] }),
    },
  ],
}).addEventListeners();
