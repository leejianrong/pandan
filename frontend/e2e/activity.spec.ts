import { expect, test } from "@playwright/test";
import { cleanupE2eBoards, createCard, openFreshBoard, openView, uniqueTitle } from "./helpers";

// KAN-18 activity feed: the panel renders recent, newest-first activity for the
// active board, and honours the read API. Also captures light + dark screenshots
// as per-test output artifacts (testInfo.outputPath — CI-safe on any runner).

test.afterAll(async () => {
  await cleanupE2eBoards();
});

async function setTheme(page: import("@playwright/test").Page, theme: "light" | "dark") {
  await page.addInitScript((t) => {
    try {
      localStorage.setItem("kanban.theme", t);
    } catch {
      /* ignore */
    }
  }, theme);
}

test("activity panel renders recorded activity, newest first", async ({ page }) => {
  await openFreshBoard(page);

  // Generate a few activity rows: two creates + one move.
  const a = uniqueTitle("activity-a");
  const b = uniqueTitle("activity-b");
  await createCard(page, "Todo", a);
  await createCard(page, "Todo", b);

  // Open the Activity view via the top-bar nav.
  await openView(page, "Activity");

  await expect(page.getByRole("heading", { name: "Activity", exact: true })).toBeVisible();
  const feed = page.locator(".feed");
  await expect(feed).toBeVisible();

  // At least the two card-created rows (plus the board-created row) show up, and
  // the newest (the second card created) leads the list.
  const rows = feed.locator(".feed-row");
  await expect(rows.first()).toContainText(b);
  expect(await rows.count()).toBeGreaterThanOrEqual(3);
});

test("activity panel screenshots — light + dark", async ({ page }, testInfo) => {
  await setTheme(page, "light");
  await openFreshBoard(page);
  await createCard(page, "Todo", uniqueTitle("shot"));
  await openView(page, "Activity");
  await expect(page.locator(".feed")).toBeVisible();
  // testInfo.outputPath resolves under the per-test output dir, which exists on
  // any runner (local or CI) — no hardcoded absolute path.
  await page.screenshot({ path: testInfo.outputPath("activity-light.png"), fullPage: true });

  // Flip to dark via the top-bar theme toggle and re-shoot the same panel.
  await page.getByRole("button", { name: "Switch to dark theme" }).click();
  await expect(page.locator(':root[data-theme="dark"]')).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("activity-dark.png"), fullPage: true });
});

// ADR 0027 (PAN-225): a write made through an agent token reads "<label>, for <owner>"
// with an agent marker; a human's own write shows no marker.
test("an agent-token write is attributed to its label and owner", async ({ page }) => {
  const boardName = await openFreshBoard(page);
  const boards = await (await page.request.get("/api/v1/boards")).json();
  const board = boards.find((b: { name: string }) => b.name === boardName);

  const tok = await page.request.post("/api/v1/tokens", {
    data: { name: "e2e agent", kind: "agent", label: "e2e-alex" },
  });
  expect(tok.ok()).toBeTruthy();
  const { token, id } = await tok.json();

  const title = uniqueTitle("by-agent");
  // A cookie-less request context, so only the bearer identifies the writer.
  const created = await (await import("@playwright/test")).request.newContext({
    baseURL: new URL(page.url()).origin,
  });
  const res = await created.post("/api/v1/cards", {
    data: { title, board_id: board.id },
    headers: { Authorization: `Bearer ${token}` },
  });
  expect(res.ok()).toBeTruthy();
  await created.dispose();

  await openView(page, "Activity");
  const row = page.locator(".feed .feed-row", { hasText: title });
  await expect(row).toContainText("e2e-alex, for");
  await expect(row.locator(".agent-chip")).toBeVisible();

  await page.request.delete(`/api/v1/tokens/${id}`);
});
