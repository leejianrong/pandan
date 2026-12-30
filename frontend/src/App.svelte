<script lang="ts">
  import { onMount } from "svelte";
  import { Briefcase, Hand, KeyRound, Keyboard, LogOut, Menu, NotebookText, ExternalLink, Moon, Search, Settings, Sun, UsersRound } from "lucide-svelte";
  import Activity from "./lib/components/Activity.svelte";
  import Backlog from "./lib/components/Backlog.svelte";
  import Board from "./lib/components/Board.svelte";
  import Dashboard from "./lib/components/Dashboard.svelte";
  import Brand from "./lib/components/Brand.svelte";
  import Epics from "./lib/components/Epics.svelte";
  import Labels from "./lib/components/Labels.svelte";
  import Inbox from "./lib/components/Inbox.svelte";
  import Landing from "./lib/components/Landing.svelte";
  import BoardDialogs from "./lib/components/BoardDialogs.svelte";
  import CommandPalette from "./lib/components/CommandPalette.svelte";
  import DeviceApproval from "./lib/components/DeviceApproval.svelte";
  import NavRail from "./lib/components/NavRail.svelte";
  import type { RailView } from "./lib/components/NavRail.svelte";
  import Portfolio from "./lib/components/Portfolio.svelte";
  import NeedsYou from "./lib/components/NeedsYou.svelte";
  import Tokens from "./lib/components/Tokens.svelte";
  import Members from "./lib/components/Members.svelte";
  import Workspaces from "./lib/components/Workspaces.svelte";
  import Trash from "./lib/components/Trash.svelte";
  import ShortcutsHelp from "./lib/components/ShortcutsHelp.svelte";
  import { DropdownMenu } from "./lib/components/ui";
  import type { MenuItem } from "./lib/components/ui";
  import { activeBoard, refetch, refetchBacklog, refetchBoards, refetchCycles, refetchEpics, refetchColumns, refetchLabels, refetchViews, setQuery } from "./lib/board.svelte";
  import { refetchTokens } from "./lib/tokens.svelte";
  import { refetchWorkspaces } from "./lib/workspaces.svelte";
  import { startNotificationPolling, stopNotificationPolling } from "./lib/notifications.svelte";
  import { setSessionUser } from "./lib/session.svelte";
  import { initTheme, themeStore, toggleTheme } from "./lib/theme.svelte";
  import { kbd } from "./lib/keyboard.svelte";
  import { getCurrentUser, logout, type AuthorizeParams, type CurrentUser } from "./lib/api";

  // Every board-scoped view is reachable from the persistent NavRail
  // (NR-1..NR-4, KAN-1148..KAN-1151 — replaced the old hamburger+SideNav
  // drawer); Tokens/Workspaces live in the avatar menu (NR-3). Still no
  // client-side router — a conditional render keyed on `view`.
  let view = $state<
    | "board"
    | "dashboard"
    | "epics"
    | "labels"
    | "backlog"
    | "activity"
    | "tokens"
    | "needs-you"
    | "portfolio"
    | "members"
    | "workspaces"
    | "trash"
    | "settings"
  >("portfolio");
  // `/?view=board` deep-links a view at load (Home is the default, PAN-294).
  const DEEP_LINK_VIEWS = ["board", "dashboard", "epics", "labels", "backlog", "activity", "needs-you", "members", "trash"];

  // The nav rail's open state (NR-5 — a follow-up UI pass reverting the
  // always-visible rail to a collapsible overlay, closed by default at every
  // viewport width; see nav-rail-shaping.md D6, which deferred this rather
  // than ruling it out). Owned here since App.svelte drives the toggle button.
  // PAN-293: on a wide viewport it is a persistent column (open by default, the choice is
  // remembered); on a narrow one it is a drawer, closed until the toggle opens it.
  const WIDE_QUERY = "(min-width: 900px)";
  const SIDEBAR_KEY = "pandan.sidebar";
  const startsWide = typeof window !== "undefined" && window.matchMedia(WIDE_QUERY).matches;
  let wide = $state(startsWide);
  let railOpen = $state(startsWide && localStorage.getItem(SIDEBAR_KEY) !== "closed");
  let topbarH = $state(56);
  // What the top bar's breadcrumb calls each view.
  const PROJECT_VIEWS: Record<string, string> = {
    board: "Board",
    backlog: "Backlog",
    dashboard: "Dashboard",
    epics: "Epics",
    labels: "Labels",
    activity: "Activity",
    members: "Members",
    trash: "Trash",
  };
  const GLOBAL_VIEWS: Record<string, string> = {
    portfolio: "Home",
    "needs-you": "Needs you",
    tokens: "Tokens",
    workspaces: "Workspaces",
    settings: "Settings",
  };
  $effect(() => {
    const mq = window.matchMedia(WIDE_QUERY);
    const onChange = () => {
      wide = mq.matches;
      railOpen =
        wide && localStorage.getItem(SIDEBAR_KEY) !== "closed";
    };
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  });
  function toggleRail() {
    railOpen = !railOpen;
    if (wide) localStorage.setItem(SIDEBAR_KEY, railOpen ? "open" : "closed");
  }

  // The ⌘K command palette's open state (V35, KAN-299).
  let paletteOpen = $state(false);

  // The notification inbox popover's open state (V39, KAN-303). Owned here
  // (not in Inbox.svelte) so it's bindable from the top level.
  let inboxOpen = $state(false);

  // ⌘K / Ctrl-K toggles the command palette. This is a deliberate GLOBAL — it
  // fires even while focus is in an input/search box (that's the whole point of a
  // command palette), so we don't guard against a focused field here; we only ever
  // react to the ⌘/Ctrl + K chord, so ordinary typing is never hijacked. Escape and
  // the backdrop close it (handled by the Modal the palette mounts in).
  function onWindowKeydown(e: KeyboardEvent) {
    if ((e.metaKey || e.ctrlKey) && (e.key === "k" || e.key === "K")) {
      e.preventDefault();
      paletteOpen = !paletteOpen;
    }
  }

  // Tokens are user-scoped (not board-scoped), so load them lazily the first time
  // the Tokens view is opened.
  function show(next: typeof view) {
    view = next;
    if (next === "tokens") refetchTokens();
  }

  // Navigating from the rail. Board is one of the rail's items since NR-2
  // (the top-bar pill it used to be is gone for good). The rail closes
  // itself on pick (NavRail.svelte's pick()); nothing further to do here.
  function navigateFromRail(next: RailView) {
    show(next);
  }

  // Auth gating (M3 V6, A9): undefined = check in flight; null = logged out (show
  // the landing); a user = logged in (show the board). No client-side router — a
  // conditional render, matching the Board|Epics toggle style.
  let user = $state<CurrentUser | null | undefined>(undefined);

  // The avatar's initial. Derived (not inline) because the DropdownMenu trigger is
  // a snippet closure, where the `{:else user}` template narrowing doesn't reach.
  const avatarInitial = $derived((user?.email ?? "?").charAt(0).toUpperCase());

  // Device-flow consent screen (ADR 0024, KAN-1729): reached via a deep link
  // (`?user_code=…`) `pandan auth login` prints/opens, never through normal
  // in-app navigation — there is deliberately no NavRail/palette entry for it.
  // Read once at mount (no client-side router to react to later changes) and
  // rendered in place of the normal main content while set, so signing out and
  // back in (or a stray reload) doesn't lose the pending approval mid-flow.
  let deviceUserCode = $state<string | null>(null);

  // The authorization_code+PKCE consent screen's second entry path (ADR 0026,
  // KAN-1735): an OAuth client's `GET /auth/authorize` redirect lands the
  // browser back here with these forwarded as query params. Same read-once-
  // at-mount, same "no router" reasoning as `deviceUserCode` above; mutually
  // exclusive with it in practice (a link is one or the other).
  let authorizeParams = $state<AuthorizeParams | null>(null);

  function clearDeviceLink() {
    deviceUserCode = null;
    authorizeParams = null;
    const url = new URL(window.location.href);
    for (const key of [
      "user_code",
      "client_id",
      "redirect_uri",
      "code_challenge",
      "code_challenge_method",
      "resource",
      "scope",
      "state",
    ]) {
      url.searchParams.delete(key);
    }
    window.history.replaceState({}, "", url);
  }

  onMount(async () => {
    initTheme();
    const search = new URLSearchParams(window.location.search);
    deviceUserCode = search.get("user_code");
    const deep = search.get("view");
    if (deep && DEEP_LINK_VIEWS.includes(deep)) view = deep as typeof view;
    const clientId = search.get("client_id");
    const redirectUri = search.get("redirect_uri");
    const codeChallenge = search.get("code_challenge");
    const codeChallengeMethod = search.get("code_challenge_method");
    const resource = search.get("resource");
    if (!deviceUserCode && clientId && redirectUri && codeChallenge && codeChallengeMethod && resource) {
      authorizeParams = {
        client_id: clientId,
        redirect_uri: redirectUri,
        code_challenge: codeChallenge,
        code_challenge_method: codeChallengeMethod,
        resource,
        scope: (search.get("scope") as "read" | "write" | null) ?? "write",
        state: search.get("state"),
      };
    }
    try {
      user = await getCurrentUser();
    } catch {
      // Treat an unreachable/erroring auth check as logged-out (show the landing)
      // rather than getting stuck on a blank screen.
      user = null;
    }
    // Expose the user id for delete-own affordances deep in the tree (comments).
    setSessionUser(user?.id ?? null);
    // Load boards first (picks the active board), then that board's cards + epics.
    if (user) {
      await refetchBoards();
      refetch();
      refetchEpics();
      refetchLabels();
      refetchColumns();
      refetchViews();
      refetchBacklog();
      refetchCycles();
      // Workspaces are user-scoped, not board-scoped (M9 V70) — load once here, not
      // per-board-switch, and eagerly (not lazily like Tokens) because the
      // BoardSwitcher's Workspace picker needs the list too.
      refetchWorkspaces();
      // Start polling the notification inbox (V39, KAN-303) — user-scoped, so it
      // runs independent of the active board and keeps the top-bar badge fresh.
      startNotificationPolling();
    }
  });

  async function handleLogout() {
    // Stop the inbox poll before the session goes away (also clears the badge).
    stopNotificationPolling();
    await logout();
    user = null;
    setSessionUser(null);
  }

  // Avatar dropdown menu (KAN-319/U4): the signed-in email (as a heading/subtitle),
  // Tokens + Workspaces (folded in here since NR-3, KAN-1150 — account-scoped per the
  // nav-ia-audit, never in the rail), a Settings entry (stub view), and Log out
  // (danger). Replaces the always-on inline email + logout icon that used to
  // crowd the top bar.
  const avatarMenuItems: MenuItem[] = [
    { label: "Home", icon: Briefcase, onSelect: () => show("portfolio") },
    { label: "Needs you", icon: Hand, onSelect: () => show("needs-you") },
    { label: "Tokens", icon: KeyRound, onSelect: () => show("tokens") },
    { label: "Workspaces", icon: UsersRound, onSelect: () => show("workspaces") },
    { label: "Settings", icon: Settings, onSelect: () => show("settings"), separatorBefore: true },
    {
      label: "Keyboard shortcuts",
      icon: Keyboard,
      hint: "?",
      onSelect: () => (kbd.helpOpen = true),
    },
    {
      label: "Log out",
      icon: LogOut,
      danger: true,
      separatorBefore: true,
      onSelect: handleLogout,
    },
  ];

  // Full-text search (M5 V15, KAN-248): typing merges a `q` into the active card
  // query and refetches (server-authoritative — the board shows exactly what the
  // server returned for the query). Debounced so a keystroke burst is one request;
  // searching jumps to the board view so the ranked hits are visible.
  let searchText = $state("");
  let searchTimer: ReturnType<typeof setTimeout> | undefined;
  function onSearchInput(value: string) {
    searchText = value;
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      view = "board";
      setQuery({ q: value.trim() || undefined });
    }, 200);
  }
</script>

<svelte:window onkeydown={onWindowKeydown} />

{#if user === undefined}
  <!-- Auth check in flight: render nothing so the landing doesn't flash. -->
{:else if user === null}
  <Landing />
{:else}
  <header class="topbar" bind:offsetHeight={topbarH}>
    <button
      class="icon-btn nav-toggle"
      aria-label="Toggle menu"
      aria-expanded={railOpen}
      onclick={toggleRail}
    >
      <Menu size={18} />
    </button>
    <Brand />
    <nav class="crumbs" aria-label="Breadcrumb">
      {#if PROJECT_VIEWS[view] && activeBoard()}
        <span class="crumb-project">{activeBoard()?.name}</span>
        {#if activeBoard()?.role && activeBoard()?.role !== "owner"}
          <span class="role-badge" title="Shared board — you are a {activeBoard()?.role}">{activeBoard()?.role}</span>
        {/if}
        <span class="crumb-sep" aria-hidden="true">/</span>
        <span class="crumb-view">{PROJECT_VIEWS[view]}</span>
        {#if activeBoard()?.cuttlefish_url}
          <a class="icon-btn" href={activeBoard()?.cuttlefish_url} target="_blank" rel="noopener noreferrer" title="Open in Cuttlefish" aria-label="Open in Cuttlefish"><ExternalLink size={16} /></a>
        {/if}
        {#if activeBoard()?.kaya_url}
          <a class="icon-btn" href={activeBoard()?.kaya_url} target="_blank" rel="noopener noreferrer" title="Open in Kaya" aria-label="Open in Kaya"><NotebookText size={16} /></a>
        {/if}
      {:else}
        <span class="crumb-view">{GLOBAL_VIEWS[view] ?? ""}</span>
      {/if}
    </nav>
    <div class="topbar-search">
      <Search size={15} aria-hidden="true" />
      <input
        type="search"
        placeholder="Search cards or ticket (ENG-14)…"
        aria-label="Search cards"
        value={searchText}
        oninput={(e) => onSearchInput(e.currentTarget.value)}
      />
    </div>
    <div class="topbar-user">
      <Inbox bind:open={inboxOpen} />
      <button
        class="icon-btn theme-toggle"
        title={themeStore.theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
        aria-label={themeStore.theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
        onclick={toggleTheme}
      >
        {#if themeStore.theme === "dark"}
          <Sun size={16} />
        {:else}
          <Moon size={16} />
        {/if}
      </button>
      <DropdownMenu
        items={avatarMenuItems}
        heading="Signed in as"
        subtitle={user.email}
        triggerClass="user-avatar"
        triggerLabel="Account menu"
        align="end"
      >
        {#snippet trigger()}
          {avatarInitial}
        {/snippet}
      </DropdownMenu>
    </div>
  </header>
  <BoardDialogs />

  <CommandPalette bind:open={paletteOpen} navigate={(v) => show(v as typeof view)} />

  <!-- app-shell: NavRail is a fixed-position overlay (NR-5), not a layout
       column, so main is always full-width regardless of railOpen. -->
  <div class="app-shell" style="--topbar-h: {topbarH}px">
    <NavRail
      {view}
      open={railOpen}
      {wide}
      onNavigate={navigateFromRail}
      onClose={() => (railOpen = false)}
      onSearch={() => (paletteOpen = true)}
    />
    <main>
      {#if deviceUserCode}
        <DeviceApproval mode="device" userCode={deviceUserCode} onDone={clearDeviceLink} />
      {:else if authorizeParams}
        <DeviceApproval mode="authorize" {authorizeParams} onDone={clearDeviceLink} />
      {:else if view === "board"}
        <Board />
      {:else if view === "dashboard"}
        <Dashboard navigate={() => show("board")} />
      {:else if view === "epics"}
        <Epics />
      {:else if view === "labels"}
        <Labels />
      {:else if view === "backlog"}
        <Backlog />
      {:else if view === "activity"}
        <Activity />
      {:else if view === "portfolio"}
        <Portfolio navigate={() => show("board")} />
      {:else if view === "needs-you"}
        <NeedsYou />
      {:else if view === "tokens"}
        <Tokens />
      {:else if view === "members"}
        <Members />
      {:else if view === "workspaces"}
        <Workspaces />
      {:else if view === "settings"}
        <section class="settings-stub">
          <h2>Settings</h2>
          <p>Account settings are coming soon.</p>
          <p>
            Looking for personal access tokens?
            <button class="link" onclick={() => show("tokens")}>Open Tokens →</button>
          </p>
        </section>
      {:else}
        <Trash />
      {/if}
    </main>
  </div>

  <!-- Keyboard-shortcuts help overlay (V36, KAN-300). Mounted here at the top level
       (not inside Board) so the avatar menu's "Keyboard shortcuts" entry (KAN-392)
       can open it from ANY view, not just the board. The board's `?` shortcut sets
       the same `kbd.helpOpen` flag, so it still opens here. -->
  {#if kbd.helpOpen}
    <ShortcutsHelp />
  {/if}
{/if}

<style>
  /* PAN-293: on a wide viewport the sidebar is a sticky column beside main; on a narrow one
     it is a fixed drawer and takes no flow space. */
  .app-shell {
    display: flex;
    align-items: flex-start;
    min-height: 0;
  }
  .app-shell > :global(main) {
    flex: 1;
    min-width: 0;
  }

  /* Rail toggle (NR-5): same icon-btn treatment as the theme toggle/close
     buttons elsewhere, just first in the topbar. */
  .nav-toggle {
    flex: none;
  }

  .settings-stub {
    max-width: 32rem;
    color: var(--muted);
  }
  .settings-stub h2 {
    color: var(--text);
    margin-top: 0;
  }
  .settings-stub .link {
    border: none;
    background: none;
    padding: 0;
    font: inherit;
    color: var(--accent);
    cursor: pointer;
  }
  .settings-stub .link:hover {
    text-decoration: underline;
  }
  /* Zero padding (same shape as app.css's button.link) — flagged there
     too: a background wash would clip tight with no room, so only a
     focus outline is added rather than a full state layer. */
  .settings-stub .link:focus-visible {
    outline: 2px solid var(--accent);
    outline-offset: 2px;
  }
</style>
