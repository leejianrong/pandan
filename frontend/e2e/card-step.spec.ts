import { expect, test } from "@playwright/test";
import { cardInColumn, cleanupE2eBoards, createCard, openFreshBoard, uniqueTitle } from "./helpers";

// PAN-297: the card view steps to the neighbouring card in its column, by button or by the
// up/down arrow keys.
test.afterAll(() => cleanupE2eBoards());

test("the card view steps to the neighbouring card", async ({ page }) => {
  await openFreshBoard(page);
  const a = uniqueTitle("stepA");
  const b = uniqueTitle("stepB");
  await createCard(page, "Todo", a);
  await createCard(page, "Todo", b);

  await cardInColumn(page, "Todo", a).click();
  const dialog = page.getByRole("dialog", { name: new RegExp(a) });
  await expect(dialog).toBeVisible();

  // One neighbour exists, so exactly one of the two buttons is enabled.
  const prev = dialog.getByRole("button", { name: "Previous card" });
  const next = dialog.getByRole("button", { name: "Next card" });
  const useNext = await next.isEnabled();
  await (useNext ? next : prev).click();
  await expect(page.getByRole("dialog", { name: new RegExp(b) })).toBeVisible();

  // And back with the arrow key (focus on the dialog chrome, not in a field).
  await page.getByRole("dialog", { name: new RegExp(b) }).locator(".ticket").click();
  await page.keyboard.press(useNext ? "ArrowUp" : "ArrowDown");
  await expect(page.getByRole("dialog", { name: new RegExp(a) })).toBeVisible();
});
