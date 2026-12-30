import { expect, test } from "@playwright/test";
import { cleanupE2eBoards, dropzone, openFreshBoard } from "./helpers";

// PAN-254: the column editor in the board's actions menu. Changes show on the board
// without a reload, and a rename keeps the key (so the card stays where it is).
test.afterAll(() => cleanupE2eBoards());

test("add and rename a column from the editor; the board updates without reload", async ({
  page,
}) => {
  await openFreshBoard(page);

  await page.getByRole("navigation", { name: "Views" }).getByRole("button", { name: "Board actions" }).click();
  await page.getByRole("menuitem", { name: "Edit columns" }).click();
  const dialog = page.getByRole("dialog", { name: "Board columns" });

  await dialog.getByLabel("New column name").fill("Verification");
  await dialog.getByLabel("New column category").selectOption("active");
  await dialog.getByRole("button", { name: "Add column" }).click();
  await expect(dialog.getByLabel("Name of Verification")).toBeVisible();

  const rename = dialog.getByLabel("Name of Verification");
  await rename.fill("Checking");
  await rename.press("Tab");
  await expect(dialog.getByLabel("Name of Checking")).toBeVisible();

  await dialog.getByRole("button", { name: "Done", exact: true }).click();
  await expect(dropzone(page, "Checking")).toBeVisible();
  await expect(dropzone(page, "Todo")).toBeVisible();
});
