/** Axe trên từng story. Cần `npm run build-storybook` trước; không có thì bỏ qua. */
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";

const dir = "storybook-static";
const stories: string[] = existsSync(dir) ? Object.keys(JSON.parse(readFileSync(join(dir, "index.json"), "utf8")).entries) : [];
test.skip(!stories.length, "chưa build Storybook");

test("mọi story không có lỗi a11y", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" }); // axe đo nhầm tương phản khi thẻ còn đang hiện dần
  await page.route("http://storybook.test/**", (route) => {
    const file = join(dir, decodeURIComponent(new URL(route.request().url()).pathname));
    return existsSync(file) ? route.fulfill({ path: file }) : route.fulfill({ status: 404 });
  });
  for (const id of stories) {
    // addon a11y cũng tự chạy axe trên trang này; hai lượt axe cùng lúc thì hỏng nên tắt lượt của addon
    await page.goto(`http://storybook.test/iframe.html?id=${encodeURIComponent(id)}&viewMode=story&globals=a11y.manual:!true`);
    await page.locator("#storybook-root > *").first().waitFor();
    await page.evaluate(() => Promise.all(document.getAnimations().map((a) => a.finished)));
    // Bài học là "các phần bằng nhau": mọi ô của cùng một thanh phải rộng như nhau
    const uneven = await page.locator("#storybook-root .auto-cols-fr").evaluateAll((bars) =>
      bars.filter((bar) => { const w = [...bar.children].map((c) => c.getBoundingClientRect().width); return Math.max(...w) - Math.min(...w) > 0.1; }).length);
    expect(uneven, id).toBe(0);
    const { violations } = await new AxeBuilder({ page }).include("#storybook-root").withTags(["wcag2a", "wcag2aa", "wcag22aa"]).analyze();
    expect(violations.map((v) => `${id} ${v.id}: ${v.nodes.map((n) => n.target).join(", ")}`)).toEqual([]);
  }
});
