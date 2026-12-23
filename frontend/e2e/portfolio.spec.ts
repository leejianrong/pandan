import { expect, test } from "@playwright/test";
import { cleanupE2eBoards, openAccountMenuView, openFreshBoard, uniqueTitle } from "./helpers";

// PAN-260: the portfolio ranks projects by what needs the person, filters by
// lifecycle, and opens a board on click. Boards/cards are seeded through the API.
test.afterAll(() => cleanupE2eBoards());

async function makeBoard(page, name: string, lifecycle?: string): Promise<number> {
  const r = await page.request.post("/api/v1/boards", { data: { name, lifecycle } });
  expect(r.ok()).toBeTruthy();
  return (await r.json()).id;
}

test("needs-you projects come first, archived are hidden until asked for", async ({ page }) => {
  await openFreshBoard(page);
  const calm = await makeBoard(page, uniqueTitle("calm"));
  const urgent = await makeBoard(page, uniqueTitle("urgent"));
  const old = await makeBoard(page, uniqueTitle("old"), "archived");
  // Flag a card on the "urgent" board, listed AFTER the calm one by id.
  const card = await (
    await page.request.post("/api/v1/cards", { data: { title: "ask", board_id: urgent } })
  ).json();
  await page.request.post(`/api/v1/cards/${card.id}/needs-human`, {
    data: { attention_note: "look" },
  });

  await openAccountMenuView(page, "Portfolio");
  const rows = page.locator(".portfolio-row");
  await expect(rows.first()).toHaveAttribute("data-board-id", String(urgent));
  await expect(page.locator(`.portfolio-row[data-board-id="${calm}"]`)).toBeVisible();
  await expect(page.locator(`.portfolio-row[data-board-id="${old}"]`)).toHaveCount(0);

  await page.getByLabel("archived").check();
  await expect(page.locator(`.portfolio-row[data-board-id="${old}"]`)).toBeVisible();
  await page.getByLabel("archived").uncheck();

  await page.locator(`.portfolio-row[data-board-id="${calm}"]`).click();
  await expect(page.getByRole("heading", { name: "Todo", exact: true })).toBeVisible();
});

// PAN-261: a signal shows its reason on the row, and the threshold that trips it is editable.
test("lowering the WIP limit flags a busy project with its reason", async ({ page }) => {
  await openFreshBoard(page);
  const busy = await makeBoard(page, uniqueTitle("busy"));
  for (const t of ["a", "b"]) {
    const card = await (
      await page.request.post("/api/v1/cards", { data: { title: t, board_id: busy } })
    ).json();
    await page.request.post(`/api/v1/cards/${card.id}/move`, { data: { column: "in_progress" } });
  }
  await openAccountMenuView(page, "Portfolio");
  const row = page.locator(`.portfolio-row[data-board-id="${busy}"]`);
  await expect(row.locator('[data-signal="over_wip"]')).toHaveCount(0);

  await page.getByText("Health thresholds").click();
  await page.getByLabel("WIP limit").fill("1");
  await page.getByLabel("WIP limit").blur();
  await expect(row.locator('[data-signal="over_wip"]')).toContainText("2 in progress (limit 1)");
});
