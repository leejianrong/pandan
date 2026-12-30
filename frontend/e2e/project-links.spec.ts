import { expect, test } from "@playwright/test";
import { cleanupE2eBoards, openFreshBoard } from "./helpers";

// PAN-264: a board's Cuttlefish and Kaya links show as header icons; unset links hide them.
test.afterAll(() => cleanupE2eBoards());

test("project link icons appear only for links that are set", async ({ page }) => {
  const boardName = await openFreshBoard(page);
  await expect(page.getByRole("link", { name: "Open in Cuttlefish" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Open in Kaya" })).toHaveCount(0);

  const boards = await (await page.request.get("/api/v1/boards")).json();
  const board = boards.find((b: { name: string }) => b.name === boardName);
  await page.request.patch(`/api/v1/boards/${board.id}`, {
    data: { cuttlefish_url: "https://cuttlefish.example/p/1" },
  });
  await page.goto("/?view=board");

  await expect(page.getByRole("link", { name: "Open in Cuttlefish" })).toHaveAttribute(
    "href",
    "https://cuttlefish.example/p/1",
  );
  await expect(page.getByRole("link", { name: "Open in Kaya" })).toHaveCount(0);
});
