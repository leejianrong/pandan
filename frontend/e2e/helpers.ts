import { resolve } from "node:path";

import {
  expect,
  request,
  type APIRequestContext,
  type Locator,
  type Page,
} from "@playwright/test";

// Every card these tests create is prefixed so they can be cleaned up and so the
// suite tolerates pre-existing dev data (tests run against the docker-compose DB).
export const E2E_PREFIX = "e2e-";
// The backend origin the cleanup helpers hit directly (not through the Vite proxy).
// ENV-overridable (KAN-391) so a worktree run on non-default ports resolves the
// right backend: an explicit API_ORIGIN wins, else it's derived from BACKEND_PORT,
// both defaulting to today's http://localhost:8000 so CI + normal dev are unchanged.
// Exported: also the value `app.oauth_authorize.canonical_mcp_resource` computes
// server-side (Vite's proxy rewrites the Host header to the backend's own origin,
// not the frontend's — see authorize-flow.spec.ts), so it's what any RFC 8707
// `resource` param an e2e test builds by hand must match.
export const API_ORIGIN =
  process.env.API_ORIGIN ??
  `http://localhost:${Number(process.env.BACKEND_PORT) || 8000}`;

export function uniqueTitle(label = "card"): string {
  return `${E2E_PREFIX}${label}-${Date.now()}-${Math.floor(Math.random() * 1e6)}`;
}

// A stubbed signed-in user, still used by login.spec (a pure frontend gating test
// that never touches the real API). Its email matches the real e2e login below so
// top-bar assertions are consistent.
export const E2E_USER = {
  id: "00000000-0000-0000-0000-000000000001",
  email: "e2e@example.com",
  is_active: true,
  is_superuser: false,
  is_verified: true,
};

// A REAL backend session (M3 V8): /api/v1 is now owner-gated, so a page.route stub
// of /users/me is no longer enough — the API checks a real httpOnly cookie. The
// e2e-only `POST /auth/test-login` (gated by E2E_AUTH_BYPASS, see playwright.config)
// mints that session. maxRedirects:0 keeps the login's 302→"/" from being followed,
// so the Set-Cookie on the 302 lands in the context's cookie jar directly. Call
// before navigating; the cookie is then sent on the SPA's fetches.
export async function login(page: Page, email = E2E_USER.email): Promise<void> {
  const res = await page.request.post("/auth/test-login", {
    data: { email },
    maxRedirects: 0,
  });
  if (res.status() >= 400) {
    throw new Error(`test-login failed (${res.status()}): ${await res.text()}`);
  }
}

// The sidebar (PAN-293) holds the project list and the board actions. On a narrow
// viewport it is a drawer, so open it before reaching in.
export const railOf = (page: Page) => page.getByRole("navigation", { name: "Views" });
export async function ensureRailOpen(page: Page): Promise<void> {
  const toggle = page.getByRole("button", { name: "Toggle menu" });
  if ((await toggle.getAttribute("aria-expanded")) !== "true") await toggle.click();
}

// Make a board the active one by clicking it in the sidebar's project list.
export async function switchBoard(page: Page, name: string): Promise<void> {
  await ensureRailOpen(page);
  await railOf(page).getByRole("button", { name, exact: true }).click();
}

// Create a board from the sidebar's "New board" button (creating switches to it)
// and wait for the board view to settle. Returns the name used.
export async function createBoardViaSwitcher(page: Page, name: string): Promise<string> {
  await ensureRailOpen(page);
  await railOf(page).getByRole("button", { name: "New board" }).click();
  const dialog = page.getByRole("dialog", { name: "New board" });
  await dialog.getByLabel("Board name").fill(name);
  await dialog.getByRole("button", { name: "Create", exact: true }).click();
  await expect(dialog).toBeHidden();
  await expect(page.getByRole("heading", { name: "Todo", exact: true })).toBeVisible();
  return name;
}

// Log in (real session), open the SPA, and land on a fresh, empty, owned board —
// the precondition the board specs need now that /api/v1 is owner-gated. A fresh
// board per test also keeps them independent and tolerant of pre-existing data.
export async function openFreshBoard(page: Page): Promise<string> {
  await login(page);
  await page.goto("/?view=board");
  await expect(page.getByRole("heading", { name: "Todo", exact: true })).toBeVisible();
  return createBoardViaSwitcher(page, uniqueTitle("board"));
}

// Pick an option from a U2 Select primitive (Bits UI, KAN-317) — NOT a native
// <select>, so Playwright's selectOption() doesn't apply. Click the labelled
// trigger (role=combobox), then the option (role=option, portalled to <body>, so
// queried off the page). `scope` narrows which labelled trigger (a dialog/column).
export async function pickSelect(
  page: Page,
  scope: Page | Locator,
  triggerLabel: string,
  optionLabel: string,
): Promise<void> {
  await scope.getByLabel(triggerLabel, { exact: true }).click();
  await page.getByRole("option", { name: optionLabel, exact: true }).click();
}

// Navigate to a board-scoped secondary view via the NavRail (NR-1..NR-5,
// KAN-1148..KAN-1151). The rail is a closed-by-default overlay since NR-5
// (nav-rail-shaping.md D6's deferred follow-up), opened via the topbar's
// "Open menu" toggle — picking an item both navigates and closes the rail
// again (NavRail.svelte's pick()), so each call re-opens it.
//
// Scoped to the rail (role "navigation", aria-label "Views") rather than
// page-wide, matching openAccountMenuView()'s own scoping.
export async function openView(page: Page, name: string): Promise<void> {
  // PAN-293: on a wide viewport the sidebar is open already; only open the drawer if closed.
  const toggle = page.getByRole("button", { name: "Toggle menu" });
  if ((await toggle.getAttribute("aria-expanded")) !== "true") await toggle.click();
  await page
    .getByRole("navigation", { name: "Views" })
    .getByRole("button", { name, exact: true })
    .click();
}

// Navigate to Tokens/Workspaces via the avatar account menu (NR-3, KAN-1150) —
// they're account-scoped, so they moved out of the drawer/rail entirely and
// live only here now.
export async function openAccountMenuView(page: Page, name: string): Promise<void> {
  await page.getByRole("button", { name: "Account menu" }).click();
  await page.getByRole("menuitem", { name, exact: true }).click();
}

export function column(page: Page, label: string): Locator {
  return page.locator(".column", {
    has: page.getByRole("heading", { name: label, exact: true }),
  });
}

export function dropzone(page: Page, label: string): Locator {
  return column(page, label).locator(".cards");
}

// A card's face (view mode) within a given column, matched by its title text.
// Note: only matches in view mode — in edit mode the title lives in an input.
export function cardInColumn(page: Page, label: string, title: string): Locator {
  return dropzone(page, label).locator(".card-dnd", {
    has: page.getByText(title, { exact: true }),
  });
}

export async function createCard(
  page: Page,
  columnLabel: string,
  title: string,
): Promise<void> {
  const col = column(page, columnLabel);
  await col.getByRole("button", { name: "Add card" }).click();
  await col.getByPlaceholder("Title (required)").fill(title);
  await col.getByRole("button", { name: "Create" }).click();
  await expect(cardInColumn(page, columnLabel, title)).toBeVisible();
}

// The epic list item (in the Epics view) matched by its name.
export function epicItem(page: Page, name: string): Locator {
  return page.locator(".epic-card", { has: page.getByText(name, { exact: true }) });
}

// Create an epic via the Epics view; returns its assigned ticket (e.g. "EPIC-1")
// so callers can assert a linked story's epic tag. Leaves the Epics view open.
export async function createEpic(page: Page, name: string): Promise<string> {
  await openView(page, "Epics");
  await page.getByRole("button", { name: "New epic" }).click();
  await page.getByPlaceholder("Epic name (required)").fill(name);
  await page.getByRole("button", { name: "Create" }).click();
  const item = epicItem(page, name);
  await expect(item).toBeVisible();
  return (await item.locator(".ticket").innerText()).trim();
}

// Create a story on the board linked to an existing epic (by its ticket + name).
export async function createStoryUnder(
  page: Page,
  columnLabel: string,
  title: string,
  epicTicket: string,
  epicName: string,
): Promise<void> {
  await openView(page, "Board");
  const col = column(page, columnLabel);
  await col.getByRole("button", { name: "Add card" }).click();
  await col.getByPlaceholder("Title (required)").fill(title);
  await pickSelect(page, col, "Epic", `${epicTicket} · ${epicName}`);
  await col.getByRole("button", { name: "Create" }).click();
  await expect(cardInColumn(page, columnLabel, title)).toBeVisible();
}

// svelte-dnd-action drives on pointer/mouse move with a movement threshold, so
// a coarse dragTo() won't trigger it — we drive low-level mouse steps instead.
export async function dragTo(
  page: Page,
  source: Locator,
  targetZone: Locator,
): Promise<void> {
  const s = await source.boundingBox();
  const t = await targetZone.boundingBox();
  if (!s || !t) throw new Error("missing bounding box for drag");

  const sx = s.x + s.width / 2;
  const sy = s.y + s.height / 2;
  const tx = t.x + t.width / 2;
  const ty = t.y + Math.min(t.height / 2, 40);

  await page.mouse.move(sx, sy);
  await page.mouse.down();
  await page.mouse.move(sx, sy - 8, { steps: 4 }); // nudge past the threshold
  await page.mouse.move(tx, ty, { steps: 20 }); // travel to the target zone
  await page.waitForTimeout(200);
  await page.mouse.move(tx, ty, { steps: 4 });
  await page.mouse.up();
  await page.waitForTimeout(300); // let flip animation + refetch settle
}

// Delete every e2e-prefixed board owned by the given user(s), via the API.
// Deleting a board cascades away its cards + epics, so this also cleans up
// anything created on that board. Since V10 (ADR 0015) /api/v1 is owner-gated
// with no SERVICE bypass, cleanup runs *as each owning user*: the E2E_AUTH_BYPASS
// test-login seam mints a real session per email in a throwaway request context.
// Defaults to the standard e2e user (the one openFreshBoard/login use).
export async function cleanupE2eBoards(
  emails: string[] = [E2E_USER.email],
): Promise<void> {
  for (const email of emails) {
    const ctx: APIRequestContext = await request.newContext({ baseURL: API_ORIGIN });
    try {
      // Mint a session for this user; the Set-Cookie on the 302 lands in the
      // context's cookie jar (maxRedirects:0 keeps the redirect from being chased).
      await ctx.post("/auth/test-login", { data: { email }, maxRedirects: 0 });
      const boards = await ctx.get("/api/v1/boards");
      if (boards.ok()) {
        for (const board of await boards.json()) {
          if (typeof board.name === "string" && board.name.startsWith(E2E_PREFIX)) {
            await ctx.delete(`/api/v1/boards/${board.id}`);
          }
        }
      }
    } finally {
      await ctx.dispose();
    }
  }
}

// Delete every e2e-prefixed workspace the given user(s) own (owner-role gated delete),
// via the API. Workspaces are user-scoped (not board-scoped), so — unlike a board —
// nothing cascades them away when a board is deleted; the standing autouse fixture
// only cleans up boards, so a workspace-touching spec must call this itself.
export async function cleanupE2eWorkspaces(emails: string[] = [E2E_USER.email]): Promise<void> {
  for (const email of emails) {
    const ctx: APIRequestContext = await request.newContext({ baseURL: API_ORIGIN });
    try {
      await ctx.post("/auth/test-login", { data: { email }, maxRedirects: 0 });
      const workspaces = await ctx.get("/api/v1/workspaces");
      if (workspaces.ok()) {
        for (const workspace of await workspaces.json()) {
          if (
            typeof workspace.name === "string" &&
            workspace.name.startsWith(E2E_PREFIX) &&
            workspace.role === "owner"
          ) {
            await ctx.delete(`/api/v1/workspaces/${workspace.id}`);
          }
        }
      }
    } finally {
      await ctx.dispose();
    }
  }
}

// The workspace card (in the Workspaces view) matched by its name.
export function workspaceItem(page: Page, name: string): Locator {
  return page.locator(".workspace-card", { has: page.getByText(name, { exact: true }) });
}

// Create a workspace via the Workspaces view. Leaves the Workspaces view open.
export async function createWorkspace(page: Page, name: string): Promise<void> {
  await openAccountMenuView(page, "Workspaces");
  await page.getByRole("button", { name: "New workspace" }).click();
  await page.getByPlaceholder("Workspace name (required)").fill(name);
  await page.getByRole("button", { name: "Create", exact: true }).click();
  await expect(workspaceItem(page, name)).toBeVisible();
}

// --- documentation screenshots ---------------------------------------------
// The specs that shoot the UI for the docs used to drop a "review copy" at the
// worktree root (../dashboard-light.png and friends), which meant eight PNGs sat
// untracked-then-committed at the repo root, displayed by nothing.
//
// They now write straight into the published docs' image directory, so the
// screenshots on https://leejianrong.github.io/pandan/ are regenerable: run the
// e2e suite locally and `git diff docs/guide/assets/images/` is the change.
//
// Guarded by `if (!process.env.CI)` at each call site, exactly as the root copies
// were — CI must never rewrite committed assets, it only keeps its own copy under
// testInfo.outputPath().
//
// The light/dark pair matters: the docs select between them with a `#only-light` /
// `#only-dark` URL fragment, so BOTH themes must be shot or one scheme shows a
// stale image. See docs/guide/assets/stylesheets/pandan.css.
export function docsImagePath(name: string): string {
  // cwd is frontend/ when Playwright runs, so ".." is the repo root.
  return resolve(process.cwd(), "..", "docs", "guide", "assets", "images", name);
}
