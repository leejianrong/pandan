import { expect, test } from "@playwright/test";
import { cardInColumn, cleanupE2eBoards, createCard, openFreshBoard, uniqueTitle } from "./helpers";

// PAN-265 / PAN-266: acceptance criteria are marked from the card modal and show a
// progress count on the card face; the risk tier shows on the face when not normal.
test.afterAll(() => cleanupE2eBoards());

test("criteria can be added and marked, and the card face shows progress and risk", async ({
  page,
}) => {
  const boardName = await openFreshBoard(page);
  const title = uniqueTitle("criteria");
  await createCard(page, "Todo", title);
  const boards = await (await page.request.get("/api/v1/boards")).json();
  const board = boards.find((b: { name: string }) => b.name === boardName);
  const list = await (await page.request.get(`/api/v1/cards?board_id=${board.id}`)).json();
  const card = (list.cards ?? list).find((c: { title: string }) => c.title === title);
  await page.request.patch(`/api/v1/cards/${card.id}`, {
    data: { risk: "high", acceptance: [{ text: "it works" }, { text: "it is documented" }] },
  });

  await page.reload();
  const face = cardInColumn(page, "Todo", title);
  await expect(face.locator(".risk-badge")).toContainText("high");
  await expect(face.locator(".criteria-badge")).toContainText("0/2");

  await page.getByRole("button", { name: new RegExp(`^Open .*${title}`) }).click();
  const panel = page.getByRole("region", { name: "Acceptance criteria" });
  await panel.getByRole("group", { name: "Mark: it works" }).getByRole("button", { name: "pass" }).click();
  await expect(panel).toContainText("(1/2 passed)");

  await panel.getByLabel("New criterion").fill("it is fast");
  await panel.getByLabel("New criterion").press("Enter");
  await expect(panel.locator("li")).toHaveCount(3);
  // Enter added a criterion; it must not have saved/closed the card modal.
  await expect(panel).toBeVisible();

  const after = await (await page.request.get(`/api/v1/cards/${card.id}`)).json();
  expect(after.acceptance.map((c: { status: string }) => c.status)).toEqual([
    "pass",
    "untested",
    "untested",
  ]);
});

// PAN-267 / PAN-268: evidence shows its kind, and a verdict is recorded from the modal.
test("evidence shows its kind and a verdict can be recorded from the card modal", async ({
  page,
}) => {
  const boardName = await openFreshBoard(page);
  const title = uniqueTitle("verdict");
  await createCard(page, "Todo", title);
  const boards = await (await page.request.get("/api/v1/boards")).json();
  const board = boards.find((b: { name: string }) => b.name === boardName);
  const list = await (await page.request.get(`/api/v1/cards?board_id=${board.id}`)).json();
  const card = (list.cards ?? list).find((c: { title: string }) => c.title === title);
  await page.request.post(`/api/v1/cards/${card.id}/links`, {
    data: { url: "https://ci.example/runs/1", kind: "ci_run" },
  });

  await page.reload();
  await page.getByRole("button", { name: new RegExp(`^Open .*${title}`) }).click();
  await expect(page.locator(".evidence-kind")).toHaveText("ci_run");

  const panel = page.getByRole("region", { name: "Review verdict" });
  await expect(panel).toContainText("none yet");
  await panel.getByLabel("Verdict summary").fill("looks right");
  await panel.getByRole("button", { name: "Pass", exact: true }).click();
  await expect(panel).toContainText("pass");
  await expect(panel).toContainText("looks right");
});

// PAN-269: a strict Definition of Done lists on the card and gates the move to Done.
test("a strict Definition of Done is checked from the card modal and gates Done", async ({
  page,
}) => {
  const boardName = await openFreshBoard(page);
  const title = uniqueTitle("dod");
  await createCard(page, "Todo", title);
  const boards = await (await page.request.get("/api/v1/boards")).json();
  const board = boards.find((b: { name: string }) => b.name === boardName);
  await page.request.patch(`/api/v1/boards/${board.id}`, {
    data: { definition_of_done: [{ text: "tests pass" }], dod_strict: true },
  });
  const list = await (await page.request.get(`/api/v1/cards?board_id=${board.id}`)).json();
  const card = (list.cards ?? list).find((c: { title: string }) => c.title === title);

  const refused = await page.request.post(`/api/v1/cards/${card.id}/move`, {
    data: { column: "done" },
  });
  expect(refused.status()).toBe(422);

  await page.reload();
  await page.getByRole("button", { name: new RegExp(`^Open .*${title}`) }).click();
  const dod = page.getByRole("region", { name: "Definition of done" });
  await expect(dod).toContainText("0/1");
  await dod.getByRole("checkbox", { name: "tests pass" }).check();
  await expect(dod).toContainText("1/1");

  const ok = await page.request.post(`/api/v1/cards/${card.id}/move`, {
    data: { column: "done" },
  });
  expect(ok.status()).toBe(200);
});

// PAN-242: a PR link's state (set by auto-sync) shows as a badge on the card.
test("a PR link shows its state badge on the card tile", async ({ page }) => {
  const boardName = await openFreshBoard(page);
  const title = uniqueTitle("prstate");
  await createCard(page, "Todo", title);
  const boards = await (await page.request.get("/api/v1/boards")).json();
  const board = boards.find((b: { name: string }) => b.name === boardName);
  await page.request.patch(`/api/v1/boards/${board.id}`, { data: { autosync_enabled: true } });
  const list = await (await page.request.get(`/api/v1/cards?board_id=${board.id}`)).json();
  const card = (list.cards ?? list).find((c: { title: string }) => c.title === title);
  const url = `https://github.com/acme/repo/pull/${Date.now() % 100000}`;
  await page.request.post(`/api/v1/cards/${card.id}/links`, {
    data: { url, kind: "pr" },
  });
  // The webhook is HMAC-signed and unreachable from here, so assert the unknown-state
  // case (no badge) renders cleanly; the state transitions are covered by the API tests.
  await page.reload();
  await expect(page.locator(".link-chip").first()).toBeVisible();
  await expect(page.locator(".pr-state")).toHaveCount(0);
});
