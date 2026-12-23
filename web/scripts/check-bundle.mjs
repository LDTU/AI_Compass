// JS tải lần đầu của từng trang (gzip). Ngân sách §14.9: /learn không quá 200 KB.
import { readFileSync } from "node:fs";
import { gzipSync } from "node:zlib";

const LIMIT = { learn: 200, pick: 200 };
let failed = false;
for (const page of ["index", "learn", "pick", "family", "report"]) {
  const html = readFileSync(page === "index" ? "out/index.html" : `out/${page}/index.html`, "utf8");
  const files = new Set([...html.matchAll(/<script[^>]+src="([^"]+\.js)[^"]*"(?![^>]*noModule)/gi)].map((m) => m[1]));
  const kb = [...files].reduce((sum, f) => sum + gzipSync(readFileSync(`out${f}`)).length, 0) / 1024;
  const over = LIMIT[page] && kb > LIMIT[page];
  failed ||= !!over;
  console.log(`${page.padEnd(8)} ${kb.toFixed(0)} KB gzip${LIMIT[page] ? ` / ${LIMIT[page]}` : ""}${over ? "  VƯỢT" : ""}`);
}
process.exit(failed ? 1 : 0);
