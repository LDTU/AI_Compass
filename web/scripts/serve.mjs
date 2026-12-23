// Phục vụ thư mục out/ để chạy thử và cho Playwright.
import { createReadStream, existsSync, statSync } from "node:fs";
import { createServer } from "node:http";
import { extname, join, normalize } from "node:path";

const TYPES = { ".txt": "text/plain; charset=utf-8", ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png", ".woff2": "font/woff2", ".woff": "font/woff", ".webmanifest": "application/manifest+json", ".mp3": "audio/mpeg" };
const port = Number(process.argv[2] ?? 3000);
createServer((req, res) => {
  const path = normalize(decodeURIComponent(new URL(req.url, "http://x").pathname));
  let file = join("out", path);
  if (existsSync(file) && statSync(file).isDirectory()) file = join(file, "index.html");
  const found = existsSync(file);
  res.writeHead(found ? 200 : 404, { "Content-Type": TYPES[extname(found ? file : "404.html")] ?? "application/octet-stream" });
  createReadStream(found ? file : "out/404.html").pipe(res);
}).listen(port, () => console.log(`http://localhost:${port}`));
