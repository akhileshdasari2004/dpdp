// The operator console. Screens are chosen by the URL hash, so the static export needs one page only.
// Server text is rendered as React text; the admin key lives in sessionStorage only.
import { useCallback, useEffect, useRef, useState } from "react";
import Head from "next/head";
import { flushSync } from "react-dom";
import { isAuthError, setKeyReader } from "../../lib/api";
import { memory } from "../../lib/memory";
import { Mark } from "../Mark";
import { ICONS } from "./icons";
import { Palette } from "./Palette";
import { ErrorNotice, Notice } from "./ui";
import { VIEWS } from "./views";

const KEY_STORE = "gds-admin-key";
const THEME_STORE = "gds-theme-v2";
const NAV_STORE = "gds-nav-collapsed";
const THEMES = ["system", "light", "dark"];
const GROUPS = ["Workspace", "Governance", "Developers"];
const COMMANDS = Object.entries(VIEWS).map(([route, v]) => ({ label: v.title, hint: v.group, route }))
  .concat(THEMES.map((theme) => ({ label: "Use " + theme + " theme", theme, hint: "Theme" })))
  .concat([{ label: "Open product page", href: "landing.html", hint: "Page" }]);

const routeFromHash = () => {
  const name = location.hash.replace(/^#\/?/, "").split("?")[0];
  return Object.hasOwn(VIEWS, name) ? name : "overview";
};

function PageHead({ view }) {
  return (
    <header className="page-head">
      <div className="titles">
        <h1 tabIndex={-1}>{view.title}</h1>
        <p className="lead">{view.lead}</p>
      </div>
    </header>
  );
}

// One visit to one screen. It is remounted to load again.
function Screen({ view, moveFocus, health, reload, onLoaded }) {
  const [state, setState] = useState({ status: "loading" });
  const [flash, setFlash] = useState(null);
  const root = useRef(null);

  useEffect(() => {
    let live = true;
    Promise.resolve()
      .then(() => (view.load ? view.load() : null))
      .then((data) => ({ status: "ok", data }), (error) => ({ status: "error", error }))
      .then((next) => {
        if (!live) return;
        setFlash(memory.flash);
        memory.flash = null;
        setState(next);
      });
    return () => { live = false; };
  }, [view]);

  useEffect(() => {
    if (state.status === "loading") return;
    onLoaded(state.status === "error" && isAuthError(state.error));
    // After a navigation, move focus to the page heading so keyboard and screen reader users land on the new page.
    if (moveFocus) root.current.querySelector("h1").focus({ preventScroll: true });
  }, [state]); // eslint-disable-line react-hooks/exhaustive-deps

  const { Body } = view;
  return (
    <div className="page" ref={root}>
      <PageHead view={view} />
      {flash ? <Notice kind={flash.kind} title={flash.title} body={flash.body} /> : null}
      {state.status === "loading" ? <p className="loading" role="status">Loading…</p>
        : state.status === "error" ? <ErrorNotice error={state.error} />
          : <Body data={state.data} health={health} reload={reload} />}
    </div>
  );
}

export function Console() {
  const [nav, setNav] = useState({ route: null, visit: 0, moved: false });
  const [theme, setThemeState] = useState("dark");
  const [collapsed, setCollapsedState] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const [health, setHealth] = useState(null);
  const [mac, setMac] = useState(true);
  const keyInput = useRef(null);
  const sidebar = useRef(null);
  const drawerToggle = useRef(null);
  const palette = useRef(null);
  const authFailed = useRef(false);
  const drawerOpen = useRef(false);
  drawerOpen.current = drawer;

  const view = VIEWS[nav.route] || VIEWS.overview;
  const route = nav.route || "overview";

  const reload = useCallback(() => setNav((n) => ({ ...n, visit: n.visit + 1, moved: false })), []);

  function setCollapsed(next) {
    setCollapsedState(next);
    localStorage.setItem(NAV_STORE, next ? "1" : "0");
  }
  function setTheme(choice) {
    const next = choice === "light" || choice === "system" ? choice : "dark";
    if (next === "system") document.documentElement.removeAttribute("data-theme");
    else document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem(THEME_STORE, next);
    setThemeState(next);
  }
  const closeDrawer = useCallback(() => {
    if (!drawerOpen.current) return;
    flushSync(() => setDrawer(false)); // the page must stop being inert before it can take focus
    drawerToggle.current.focus();
  }, []);

  // Gateway reachability comes from the public /health route. It says whether the gateway answers, nothing more.
  const refreshHealth = useCallback(async () => {
    let next = { state: "danger", label: "Gateway not responding" };
    try {
      const response = await fetch("/health", { cache: "no-store" });
      if (response.ok) next = { state: "ok", label: "Gateway running" };
    } catch (error) {
      next = { state: "danger", label: "Gateway not responding" };
    }
    setHealth(next);
  }, []);

  const loaded = useCallback((failedOnKey) => {
    authFailed.current = failedOnKey;
    if (failedOnKey) setCollapsedState((was) => { if (was) localStorage.setItem(NAV_STORE, "0"); return false; });
    refreshHealth();
  }, [refreshHealth]);

  useEffect(() => {
    keyInput.current.value = sessionStorage.getItem(KEY_STORE) || "";
    setKeyReader(() => keyInput.current.value.trim());
    // Re-render only when the page is showing an authentication failure. A full re-render on every key
    // change would clear text the operator has typed into the playground or the policy editor.
    const keyChanged = () => { if (authFailed.current) reload(); };
    const field = keyInput.current;
    field.addEventListener("change", keyChanged);

    setTheme(localStorage.getItem(THEME_STORE));
    setCollapsedState(localStorage.getItem(NAV_STORE) === "1");
    setMac(navigator.platform.startsWith("Mac"));
    setNav({ route: routeFromHash(), visit: 1, moved: false });

    const navigated = () => {
      setDrawer(false);
      setNav((n) => ({ route: routeFromHash(), visit: n.visit + 1, moved: true }));
    };
    const keys = (event) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        palette.current.toggle();
      } else if (event.key === "Escape") closeDrawer();
    };
    const wide = window.matchMedia("(min-width: 1024px)");
    const widened = (event) => { if (event.matches) setDrawer(false); };
    window.addEventListener("hashchange", navigated);
    document.addEventListener("keydown", keys);
    wide.addEventListener("change", widened);
    const timer = setInterval(refreshHealth, 30000);
    return () => {
      field.removeEventListener("change", keyChanged);
      window.removeEventListener("hashchange", navigated);
      document.removeEventListener("keydown", keys);
      wide.removeEventListener("change", widened);
      clearInterval(timer);
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!drawer) return undefined;
    const timer = setTimeout(() => {
      const first = sidebar.current.querySelector("a[aria-current], a");
      if (first) first.focus();
    }, 30);
    return () => clearTimeout(timer);
  }, [drawer]);

  function run(command) {
    if (command.route) location.hash = "#/" + command.route;
    else if (command.theme) setTheme(command.theme);
    else location.href = command.href;
  }

  const collapseLabel = collapsed ? "Expand navigation" : "Collapse navigation";

  return (
    <>
      <Head>
        <meta httpEquiv="Content-Security-Policy" content="default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'self'" />
        <meta name="viewport" content="width=device-width, initial-scale=1" />
        <meta name="color-scheme" content="light dark" />
        <title>{nav.route ? "GDPR Shield console: " + view.title : "GDPR Shield console"}</title>
        <link rel="icon" href="data:," />
        <link rel="stylesheet" href="style.css" />
        <script src="theme.js" />
      </Head>
      <a className="skip-link" href="#main" onClick={(e) => { e.preventDefault(); document.getElementById("main").focus(); }}>Skip to content</a>
      <div className={"app" + (collapsed ? " collapsed" : "")} id="app">
        <aside className={"sidebar" + (drawer ? " open" : "")} id="sidebar" aria-label="Console" ref={sidebar}>
          <a className="brand" href="#/overview">
            <Mark />
            <div className="brand-text">
              <span className="brand-name">GDPR Shield</span>
              <span className="brand-sub">Operator console</span>
            </div>
          </a>
          <button type="button" className="search-btn" id="open-palette" aria-haspopup="dialog" onClick={() => palette.current.toggle()}>
            <svg viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"><circle cx="7" cy="7" r="4.5" /><path d="M10.5 10.5L14 14" /></svg>
            <span className="label">Go to…</span><kbd>{mac ? "⌘K" : "Ctrl K"}</kbd>
          </button>
          <nav className="nav" id="nav" aria-label="Sections">
            {GROUPS.map((group) => (
              <div key={group} className="nav-group">
                <p className="group-label">{group}</p>
                <ul>
                  {Object.entries(VIEWS).filter(([, v]) => v.group === group).map(([name, v]) => (
                    <li key={name}>
                      <a href={"#/" + name} data-route={name} aria-current={name === nav.route ? "page" : undefined}>{ICONS[name]}<span className="label">{v.title}</span></a>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </nav>
          <div className="side-foot">
            <div className="keyfield">
              <label htmlFor="admin-key">Admin key</label>
              <input id="admin-key" type="password" autoComplete="off" spellCheck={false} aria-describedby="key-hint" ref={keyInput}
                onInput={(e) => sessionStorage.setItem(KEY_STORE, e.target.value)} />
              <p id="key-hint" className="help">Kept in this browser tab only. Cleared when the tab closes.</p>
            </div>
          </div>
        </aside>
        <div className={"scrim" + (drawer ? " open" : "")} id="scrim" aria-hidden="true" onClick={closeDrawer} />

        <div className="content" inert={drawer}>
          <header className="topbar">
            <div className="topbar-left">
              <button type="button" className="icon-btn drawer-toggle" id="drawer-toggle" aria-controls="sidebar" aria-expanded={drawer} aria-label="Open navigation"
                ref={drawerToggle} onClick={() => setDrawer(true)}>
                <svg viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"><path d="M2.5 4h11M2.5 8h11M2.5 12h11" /></svg>
              </button>
              <button type="button" className="icon-btn ghost sidebar-toggle" id="sidebar-toggle" aria-controls="sidebar" aria-expanded={!collapsed}
                aria-label={collapseLabel} title={collapseLabel} onClick={() => setCollapsed(!collapsed)}>
                <svg viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.4"><rect x="2" y="2.5" width="12" height="11" rx="2" /><path d="M6 2.5v11" /></svg>
              </button>
              <nav aria-label="Breadcrumb">
                <p className="crumbs" id="crumbs"><span className="group">{view.group + " / "}</span><strong>{view.title}</strong></p>
              </nav>
            </div>
            <div className="topbar-right">
              <span className="status-pill" id="top-health">
                <span className={"dot" + (health ? " " + health.state : "")} aria-hidden="true" />
                <span>{health ? health.label : "Gateway"}</span>
              </span>
              <div className="segmented" id="theme" role="group" aria-label="Theme">
                {THEMES.map((name) => (
                  <button key={name} type="button" data-theme={name} aria-pressed={theme === name} onClick={() => setTheme(name)}>{name[0].toUpperCase() + name.slice(1)}</button>
                ))}
              </div>
            </div>
          </header>
          <main id="main" tabIndex={-1}>
            {nav.route ? <Screen key={route + ":" + nav.visit} view={view} moveFocus={nav.moved} health={health} reload={reload} onLoaded={loaded} />
              : <div className="page"><PageHead view={view} /><p className="loading" role="status">Loading…</p></div>}
          </main>
        </div>
      </div>
      <Palette ref={palette} commands={COMMANDS} onRun={run} onOpen={closeDrawer} />
    </>
  );
}
