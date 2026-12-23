// Chạy sau `next build`: gom lib/sw.ts rồi chèn danh sách file cần có sẵn khi mất mạng.
import { injectManifest } from "@serwist/build";
import { build } from "esbuild";
import { rm } from "node:fs/promises";

const bundled = "out/sw.src.js";
await build({ entryPoints: ["lib/sw.ts"], outfile: bundled, bundle: true, minify: true, format: "iife", define: { "process.env.NODE_ENV": '"production"' } });
const { count, size, warnings } = await injectManifest({
  swSrc: bundled,
  swDest: "out/sw.js",
  globDirectory: "out",
  globPatterns: ["**/*.{html,js,css,svg,webmanifest}", "_next/static/media/*.woff2"],
  globIgnores: ["sw*.js", "404*", "_next/static/**/_buildManifest.js"],
});
await rm(bundled);
warnings.forEach((w) => console.warn(w));
console.log(`Service worker: ${count} file, ${(size / 1024).toFixed(0)} KB`);
