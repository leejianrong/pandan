import { expect, test } from "@playwright/test";
import {
  cardInColumn,
  cleanupE2eBoards,
  login,
  pickSelect,
  uniqueTitle,
} from "./helpers";

// Sprint-scoped board view (PAN-235): on a board with sprints, the board defaults
// to the current sprint; cards in another sprint leave it but stay one selector
// away. Sprints are optional — a board with none is untouched (every other spec).

test.afterAll(() => cleanupE2eBoards());

test("board defaults to the current sprint and a selector reaches the others", async ({
  page,
}) => {
  await login(page);
  const board = await (
    await page.request.post("/api/v1/boards", { data: { name: uniqueTitle("sprint-board") } })
  ).json();
  const day = 24 * 3600 * 1000;
  const mk = async (name: string, startDays: number, endDays: number) =>
    (
      await page.request.post(`/api/v1/boards/${board.id}/cycles`, {
        data: {
          name,
          starts_on: new Date(Date.now() + startDays * day).toISOString(),
          ends_on: new Date(Date.now() + endDays * day).toISOString(),
        },
      })
    ).json();
  const current = await mk(uniqueTitle("current"), -1, 13);
  const next = await mk(uniqueTitle("next"), 13, 27);

  const inCurrent = uniqueTitle("in-current");
  const inNext = uniqueTitle("in-next");
  const loose = uniqueTitle("unscheduled");
  for (const [title, cycle_id] of [
    [inCurrent, current.id],
    [inNext, next.id],
    [loose, null],
  ] as const) {
    await page.request.post("/api/v1/cards", { data: { title, board_id: board.id, cycle_id } });
  }

  await page.addInitScript((id) => {
    try {
      localStorage.setItem("kanban.activeBoardId", String(id));
    } catch {
      /* ignore */
    }
  }, board.id);
  await page.goto("/?view=board");

  await expect(cardInColumn(page, "Todo", inCurrent)).toBeVisible();
  await expect(cardInColumn(page, "Todo", loose)).toBeVisible();
  await expect(cardInColumn(page, "Todo", inNext)).toHaveCount(0);

  await pickSelect(page, page, "Sprint", next.name);
  await expect(cardInColumn(page, "Todo", inNext)).toBeVisible();
  await expect(cardInColumn(page, "Todo", inCurrent)).toHaveCount(0);

  await pickSelect(page, page, "Sprint", "All cards");
  await expect(cardInColumn(page, "Todo", inNext)).toBeVisible();
  await expect(cardInColumn(page, "Todo", inCurrent)).toBeVisible();
});

// PAN-239: a sprint past its end is flagged, and closing it is one deliberate click.
test("a past-due sprint prompts to close and rolls unfinished cards on", async ({ page }) => {
  await login(page);
  const board = await (
    await page.request.post("/api/v1/boards", { data: { name: uniqueTitle("pastdue-board") } })
  ).json();
  const day = 24 * 3600 * 1000;
  const mk = async (name: string, startDays: number, endDays: number) =>
    (
      await page.request.post(`/api/v1/boards/${board.id}/cycles`, {
        data: {
          name,
          starts_on: new Date(Date.now() + startDays * day).toISOString(),
          ends_on: new Date(Date.now() + endDays * day).toISOString(),
        },
      })
    ).json();
  const old = await mk(uniqueTitle("old"), -15, -1);
  const current = await mk(uniqueTitle("cur"), -1, 13);
  const title = uniqueTitle("unfinished");
  await page.request.post("/api/v1/cards", {
    data: { title, board_id: board.id, cycle_id: old.id },
  });

  await page.goto("/?view=board");
  await pickSelect(page, page, "Switch board", board.name);
  const banner = page.getByRole("status").filter({ hasText: "is still open" });
  await expect(banner).toContainText(old.name);
  await banner.getByRole("button", { name: /Close and move unfinished cards/ }).click();
  await expect(banner).toBeHidden();
  await expect(page.getByText(title)).toBeVisible(); // rolled into the current sprint
  const cards = await (await page.request.get(`/api/v1/cards?board_id=${board.id}`)).json();
  const moved = (cards.cards ?? cards).find((c: { title: string }) => c.title === title);
  expect(moved.cycle_id).toBe(current.id);
});
