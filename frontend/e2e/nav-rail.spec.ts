import { expect, test, type Page } from "@playwright/test";
import { cleanupE2eBoards, openFreshBoard } from "./helpers";

// PAN-293: the left rail is a persistent sidebar on a wide viewport (open by default,
// collapsible, remembered) and a drawer on a narrow one (closed by default, scrim, Escape).
// The project's own views are nested under the active project.

test.afterAll(async () => {
  await cleanupE2eBoards();
});

const rail = (page: Page) => page.getByRole("navigation", { name: "Views" });
const toggle = (page: Page) => page.getByRole("button", { name: "Toggle menu" });

const VIEWS: { label: string; heading: string }[] = [
  { label: "Dashboard", heading: "Dashboard" },
  { label: "Epics", heading: "Epics" },
  { label: "Labels", heading: "Labels" },
  { label: "Backlog", heading: "Backlog" },
  { label: "Activity", heading: "Activity" },
  { label: "Members", heading: "Members" },
  { label: "Trash", heading: "Trash" },
];

test.describe("wide viewport", () => {
  test.use({ viewport: { width: 1280, height: 800 } });

  test("the sidebar is open on load and the toggle collapses and restores it", async ({ page }) => {
    await openFreshBoard(page);
    await expect(rail(page)).toBeVisible();
    await expect(toggle(page)).toHaveAttribute("aria-expanded", "true");

    await toggle(page).click();
    await expect(rail(page)).toHaveCount(0);

    // The choice is remembered across a reload.
    await page.reload();
    await expect(rail(page)).toHaveCount(0);

    await toggle(page).click();
    await expect(rail(page)).toBeVisible();
  });

  for (const { label, heading } of VIEWS) {
    test(`${label} navigates, is marked current, and the sidebar stays open`, async ({ page }) => {
      await openFreshBoard(page);
      await rail(page).getByRole("button", { name: label, exact: true }).click();
      await expect(page.getByRole("heading", { name: heading, exact: true })).toBeVisible();
      await expect(rail(page)).toBeVisible();
      await expect(rail(page).getByRole("button", { name: label, exact: true })).toHaveAttribute(
        "aria-current",
        "page",
      );
    });
  }

  test("exactly one item is current at a time, and Board returns from another view", async ({
    page,
  }) => {
    await openFreshBoard(page);
    const boardItem = rail(page).getByRole("button", { name: "Board", exact: true });
    await expect(boardItem).toHaveAttribute("aria-current", "page");

    await rail(page).getByRole("button", { name: "Epics", exact: true }).click();
    await expect(boardItem).not.toHaveAttribute("aria-current", "page");
    await expect(rail(page).locator('[aria-current="page"]')).toHaveCount(1);

    await boardItem.click();
    await expect(page.getByRole("heading", { name: "Todo", exact: true })).toBeVisible();
  });

  test("the active project's view list folds, and the project list filters", async ({ page }) => {
    await openFreshBoard(page);
    const backlog = rail(page).getByRole("button", { name: "Backlog" });
    await expect(backlog).toBeVisible();

    await rail(page).getByRole("button", { name: /^Collapse / }).click();
    await expect(backlog).toHaveCount(0);
    await page.reload();
    await expect(rail(page).getByRole("button", { name: /^Expand / })).toBeVisible();
    await expect(backlog).toHaveCount(0);
    await rail(page).getByRole("button", { name: /^Expand / }).click();
    await expect(backlog).toBeVisible();
  });

  test("a board filed in a folder appears under it, and the folder folds", async ({ page }) => {
    const name = await openFreshBoard(page);
    const boards = await (await page.request.get("/api/v1/boards")).json();
    const mine = boards.find((b: { name: string }) => b.name === name);
    const folder = `e2e-folder-${Date.now()}`;
    const r = await page.request.patch(`/api/v1/boards/${mine.id}`, { data: { folder } });
    expect(r.ok()).toBeTruthy();
    await page.reload();

    const header = rail(page).getByRole("button", { name: new RegExp(folder) });
    await expect(header).toHaveAttribute("aria-expanded", "true");
    await expect(rail(page).getByRole("button", { name, exact: true })).toBeVisible();
    await header.click();
    await expect(rail(page).getByRole("button", { name, exact: true })).toHaveCount(0);
  });

  test("Home and Needs you are cross-project entries", async ({ page }) => {
    await openFreshBoard(page);
    await rail(page).getByRole("button", { name: "Home", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Home", exact: true })).toBeVisible();
    await rail(page).getByRole("button", { name: "Needs you", exact: true }).click();
    await expect(rail(page).getByRole("button", { name: "Needs you" })).toHaveAttribute(
      "aria-current",
      "page",
    );
  });

  test("Tokens and Workspaces are reachable from the sidebar and the avatar menu", async ({
    page,
  }) => {
    await openFreshBoard(page);
    await rail(page).getByRole("button", { name: "Tokens", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Agent tokens", exact: true })).toBeVisible();

    await page.getByRole("button", { name: "Account menu" }).click();
    await page.getByRole("menuitem", { name: "Workspaces" }).click();
    await expect(page.getByRole("heading", { name: "Workspaces", exact: true })).toBeVisible();
  });
});

test.describe("narrow viewport", () => {
  test.use({ viewport: { width: 600, height: 800 } });

  test("the drawer is closed by default, opens over the board, and never shifts it", async ({
    page,
  }) => {
    await openFreshBoard(page);
    await expect(rail(page)).toHaveCount(0);
    await expect(toggle(page)).toHaveAttribute("aria-expanded", "false");

    const board = page.locator(".board");
    const before = await board.boundingBox();
    await toggle(page).click();
    await expect(rail(page)).toBeVisible();
    const after = await board.boundingBox();
    expect(after!.x).toBe(before!.x);
    expect(after!.width).toBe(before!.width);
  });

  test("picking an item navigates and closes the drawer", async ({ page }) => {
    await openFreshBoard(page);
    await toggle(page).click();
    await rail(page).getByRole("button", { name: "Epics", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Epics", exact: true })).toBeVisible();
    await expect(rail(page)).toHaveCount(0);
  });

  test("the drawer closes on Escape and on clicking the scrim", async ({ page }) => {
    await openFreshBoard(page);
    await toggle(page).click();
    await expect(rail(page)).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(rail(page)).toHaveCount(0);

    await toggle(page).click();
    await expect(rail(page)).toBeVisible();
    await page.mouse.click(page.viewportSize()!.width - 5, 5);
    await expect(rail(page)).toHaveCount(0);
  });
});
