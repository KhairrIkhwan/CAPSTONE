"use client";
// Portal entry handles authentication, navigation, data refresh, and feature views.

import { useState, useEffect } from "react";
import {
  LayoutDashboard,
  Users,
  Files,
  BookOpen,
  Wallet,
  Settings,
  Sparkles,
  Bell,
  Plus,
  ChevronsUpDown,
  PanelLeft,
  LogOut,
  LibraryBig,
  ChevronDown,
  Menu,
  FileText,
  Check,
  Clock3,
  Layers,
  ArrowRight,
  RefreshCw,
  CalendarDays,
  Headphones,
  Activity,
  Shield,
} from "lucide-react";
import { Brand, Login } from "@/components/account";
import { Home } from "@/components/home";
import { Accounts, ReminderForm, ActivityPanel } from "@/components/operations";
import { Family, Records, Avatar } from "@/components/dashboard";
import { Catalogue, Students } from "@/components/catalogue";
import {
  Wizard,
  Details,
  ChildForm,
  ArticleForm,
  CatalogueForm,
  Entry,
} from "@/components/forms";
import Renewals, { ReviewRenewal } from "@/components/renewals";
import Assistant from "@/components/assistant";
import Guest from "@/components/guest";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import {
  api,
  Config,
  Data,
  User,
  Slot,
  Child,
  Article,
  roles,
} from "@/lib/data";

/** Select the public, login, handoff, or authenticated portal experience. */
export default function Page() {
  // Keep account state, loaded workspace data, view selection, and open dialogs together at the app boundary.
  const [config, setConfig] = useState<Config>(),
    [user, setUser] = useState<User | null>(),
    [data, setData] = useState<Data>(),
    [articles, setArticles] = useState<Article[]>([]);
  const [view, setView] = useState("Home"),
    [modal, setModal] = useState(""),
    [error, setError] = useState(""),
    [notice, setNotice] = useState(""),
    [busy, setBusy] = useState(false),
    [collapse, setCollapse] = useState(false),
    [mobile, setMobile] = useState(false);
  const [initialForm, setInitialForm] = useState<"register" | "login">();
  const [portalForm, setPortalForm] = useState(false);
  const [telegramLink, setTelegramLink] = useState("");
  const [linkSent, setLinkSent] = useState(false);
  const [linkError, setLinkError] = useState("");
  const [recipient, setRecipient] = useState("");
  const [reference, setReference] = useState(""),
    [slot, setSlot] = useState<Slot>(),
    [child, setChild] = useState<Child>(),
    [article, setArticle] = useState<Article>(),
    [kind, setKind] = useState(""),
    [entry, setEntry] = useState<Entry>();
  async function refresh() {
    // Fetch related workspace resources together so the portal renders a consistent snapshot.
    const [workspace, knowledge, me] = await Promise.all([
      api<Data>("workspace"),
      api<Article[]>("knowledge/documents"),
      api<User>("auth/me"),
    ]);
    setData(workspace);
    setArticles(knowledge);
    setUser(me);
  }
  async function init() {
    // Resolve URL-based sign-in, verification, Telegram handoff, and payment return state on first load.
    try {
      const cfg = await api<Config>("config");
      setConfig(cfg);
      const authMode = new URLSearchParams(location.search).get("auth");
      if (authMode === "register" || authMode === "login") {
        setPortalForm(true);
        setInitialForm(authMode);
      }
      if (location.hash.startsWith("#telegram=")) {
        const code = new URLSearchParams(location.hash.slice(1)).get(
          "telegram",
        );
        if (code && /^[A-Za-z0-9_-]{32}$/.test(code)) {
          localStorage.setItem("telegram-guest-link", code);
        } else {
          localStorage.removeItem("telegram-guest-link");
        }
        history.replaceState(null, "", "/");
        setInitialForm(authMode === "login" ? "login" : "register");
      } else if (location.hash === "#register" || location.hash === "#login") {
        setInitialForm(location.hash === "#register" ? "register" : "login");
      }
      if (location.hash.startsWith("#verify=")) {
        const code = location.hash.slice(8);
        history.replaceState(null, "", "/");
        await api("auth/verify", { code });
      }
      const params = new URLSearchParams(location.search);
      const target =
        params.get("renew") || params.get("pay") || params.get("success");
      if (target && /^EF-[A-F0-9]{8}$/.test(target))
        sessionStorage.setItem(
          "email-target",
          (params.has("renew") ? "renew:" : "pay:") + target,
        );
      if (params.has("inbox")) sessionStorage.setItem("email-target", "inbox");
      const linkTarget = sessionStorage.getItem("email-target");
      const account = await api<User>("auth/me").catch(() => null);
      if (account) {
        const link = localStorage.getItem("telegram-guest-link");
        const draft = link
          ? { transferred: false }
          : await api<{ transferred: boolean }>("guest/claim", {}).catch(
              () => ({ transferred: false }),
            );
        if (link) setTelegramLink(link);
        await refresh();
        if (
          draft.transferred ||
          link ||
          sessionStorage.getItem("continue-chat")
        ) {
          setView("AI assistant");
          sessionStorage.removeItem("continue-chat");
        }
      } else {
        setUser(null);
        if (linkTarget) {
          setPortalForm(true);
          setInitialForm("login");
        }
      }
      if (account && linkTarget) {
        sessionStorage.removeItem("email-target");
        history.replaceState(null, "", "/");
        if (account.role !== "parent") {
          setNotice("Open the link while signed in with the parent account.");
        } else if (linkTarget === "inbox") {
          open("Notifications");
        } else {
          const [kind, ref] = linkTarget.split(":");
          setView(kind === "renew" ? "Enrolments" : "Payments");
          if (kind === "renew") renew(ref);
          else show(ref);
        }
      }
    } catch (e) {
      setError((e as Error).message);
    }
  }
  useEffect(() => {
    init();
  }, []);
  useEffect(() => {
    if (notice) {
      const id = setTimeout(() => setNotice(""), 4000);
      return () => clearTimeout(id);
    }
  }, [notice]);
  useEffect(() => {
    if (!user) return;
    const sync = () => {
      if (document.visibilityState === "visible" && !busy && !modal)
        refresh().catch(() =>
          setError("Unable to refresh. Reload to reconnect."),
        );
    };
    const timer = setInterval(
      sync,
      config?.demo && user.role === "parent" ? 5000 : 30000,
    );
    window.addEventListener("focus", sync);
    return () => {
      clearInterval(timer);
      window.removeEventListener("focus", sync);
    };
  }, [user?.id, user?.role, config?.demo, busy, modal]);
  function open(title: string) {
    // Centralize modal opening so stale errors and mobile navigation are cleared consistently.
    setModal(title);
    setMobile(false);
    setError("");
  }
  function go(target: string) {
    // Change the dashboard section and return the page to its starting position.
    setView(target);
    open("");
    window.scrollTo(0, 0);
  }
  function remind(id = "") {
    setRecipient(id);
    open("Remind parent");
  }
  function renew(ref: string) {
    setReference(ref);
    open("Review renewal");
  }
  function show(ref: string) {
    // Open an enrolment by its human-readable reference.
    setReference(ref);
    open("Booking · " + ref);
  }
  function edit(c?: Child) {
    setChild(c);
    open(c ? "Edit profile" : "Add child");
  }
  function enrol(c?: Child, s?: Slot) {
    // Ensure a family profile exists before opening the class booking wizard.
    if (!data?.students.length) {
      setNotice("Start by adding a child profile.");
      edit();
      return;
    }
    setChild(c);
    setSlot(s);
    open("Enrol in classes");
  }
  async function run(fn: () => Promise<unknown>, message = "") {
    // Wrap write actions with shared busy state, refresh, and user-facing feedback.
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await fn();
      await refresh();
      open("");
      setNotice(message);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function logout() {
    // Revoke the server session, clear browser handoff markers, and return to the public page.
    try {
      await api("auth/logout", {});
    } finally {
      localStorage.setItem("signed-out", "1");
      sessionStorage.removeItem("email-target");
      localStorage.removeItem("telegram-guest-link");
      location.replace("/");
    }
  }
  // Keep startup visible until both configuration and the signed-in workspace are resolved.
  if (!config || user === undefined || (user && !data))
    return (
      <main className="min-h-screen grid place-items-center">
        <div>
          <Brand />
          {error ? (
            <>
              <p role="alert">{error}</p>
              <Button onClick={() => location.reload()}>Retry</Button>
            </>
          ) : (
            <p className="mt-4 animate-pulse">Loading workspace…</p>
          )}
        </div>
      </main>
    );
  // Telegram guest handoff pauses here until the user explicitly selects the account to link.
  if (user && telegramLink)
    return (
      <main className="min-h-screen grid place-items-center p-4">
        <section className="card stack p-8 w-full max-w-[440px]">
          <Brand />
          <h1>Continue in Telegram</h1>
          {linkSent ? (
            <>
              <p>
                Return to your original Telegram chat and tap Link my account.
                Then type /resume to continue booking.
              </p>
              <Button
                onClick={() => {
                  setTelegramLink("");
                  setView("AI assistant");
                }}
              >
                Open parent portal
              </Button>
            </>
          ) : (
            <>
              <p>
                You are signed in as <strong>{user.email}</strong>. Link only if
                this is the intended parent account.
              </p>
              {linkError && <p role="alert">{linkError}</p>}
              {user.role === "parent" &&
                !user.email.endsWith("@demo.invalid") && (
                  <Button
                    disabled={busy}
                    onClick={async () => {
                      setBusy(true);
                      try {
                        await api("telegram/guest-link", {
                          code: telegramLink,
                        });
                        localStorage.removeItem("telegram-guest-link");
                        setLinkSent(true);
                      } catch (e) {
                        setLinkError((e as Error).message);
                      } finally {
                        setBusy(false);
                      }
                    }}
                  >
                    Continue with this account
                  </Button>
                )}
              <Button
                variant="outline"
                disabled={busy}
                onClick={async () => {
                  try {
                    await api("auth/logout", {});
                    location.replace(
                      initialForm === "login"
                        ? "/?auth=login"
                        : "/?auth=register",
                    );
                  } catch (e) {
                    setLinkError((e as Error).message);
                  }
                }}
              >
                Use another account
              </Button>
              <button
                className="link"
                onClick={() => {
                  localStorage.removeItem("telegram-guest-link");
                  setTelegramLink("");
                }}
              >
                Cancel Telegram linking
              </button>
            </>
          )}
        </section>
      </main>
    );
  if ((!user || !data) && portalForm)
    return (
      <Login
        config={config}
        initialRegister={initialForm === "register"}
        complete={() => location.replace("/")}
      />
    );
  if (!user || !data)
    return (
      <Guest
        config={config}
        initialForm={initialForm}
        openPortal={() => {
          localStorage.removeItem("signed-out");

          location.reload();
        }}
      />
    );
  // The same shell serves families and staff, with available views derived from the account role.
  const admin = user.role !== "parent",
    superAdmin = user.role === "super_admin",
    home = view === "Home";
  const nav = [
    ["Home", LayoutDashboard],
    [admin ? "Students" : "My children", Users],
    ["Catalogue", BookOpen],
    ["Schedule", CalendarDays],
    ["Enrolments", Files],
    ["Payments", Wallet],
    ["AI assistant", Sparkles],
    [admin ? "Knowledge base" : "FAQ", LibraryBig],
    ["Support", Headphones],
    ["Activity", Activity],
    ["Accounts", Shield],
  ] as const;
  const pending = data.enrolments
    .filter((e) => e.status === "PENDING_PAYMENT")
    .map((e) => e.reference);
  const selected = data.enrolments.find((e) => e.reference === reference);
  const unread = data.notifications.filter((n) => !n.read);
  const familyProps = {
    data,
    go,
    show,
    name: user.name.split(" ")[0],
    edit,
    enrol: () => enrol(),
  };
  return (
    <div
      className={
        "shell " +
        user.role +
        " " +
        (collapse ? "collapsed " : "") +
        (mobile ? "mobile" : "")
      }
    >
      {mobile && (
        <button
          className="backdrop"
          aria-label="Close menu"
          onClick={() => setMobile(false)}
        />
      )}
      {/* Primary navigation and account actions stay fixed beside the current view. */}
      <aside>
        <Brand />
        <nav>
          {nav.map(([name, Icon], i) =>
            (!admin && i > 7) ||
            (admin && i === 3) ||
            (!superAdmin && i === 10) ? null : (
              <div key={name}>
                {i === 0 && <small>{admin ? "Workspace" : "Family"}</small>}
                {i === 6 && <small>Help & resources</small>}
                <button
                  title={name}
                  onClick={() => go(name)}
                  className={view === name ? "active" : ""}
                >
                  <Icon size={19} />
                  <span>{name}</span>
                  {name === "Payments" && pending.length > 0 && (
                    <b>{pending.length}</b>
                  )}
                </button>
              </div>
            ),
          )}
        </nav>
        <div className="grow" />
        {config.demo && (
          <button className="demo" onClick={() => open("Switch demo role")}>
            <Layers size={19} />
            <span>
              Demo workspace<em>Switch role</em>
            </span>
            <ChevronsUpDown size={15} />
          </button>
        )}
        <button title="Settings" onClick={() => open("Settings")}>
          <Settings size={19} />
          <span>Settings</span>
        </button>
        <button title="Sign out" onClick={logout}>
          <LogOut size={18} />
          <span>Sign out</span>
        </button>
      </aside>
      <main>
        {/* Portal header controls, Malaysia date, notifications, and account menu. */}
        <header>
          <div className="flex gap-4 items-center">
            <button
              aria-label="Toggle sidebar"
              onClick={() =>
                window.innerWidth <= 850
                  ? setMobile(!mobile)
                  : setCollapse(!collapse)
              }
            >
              <PanelLeft className="desktop-toggle" size={20} />
              <Menu className="mobile-toggle" size={22} />
            </button>
            <span className="font-semibold text-ink">
              {roles[user.role]} portal
            </span>
          </div>
          <div className="flex items-center gap-5">
            <span className="today">
              <CalendarDays size={16} />
              {new Date().toLocaleDateString("en-GB", {
                weekday: "short",
                day: "numeric",
                month: "short",
                year: "numeric",
                timeZone: "Asia/Kuala_Lumpur",
              })}
            </span>
            <button
              className="relative"
              aria-label="Notifications"
              onClick={() => {
                open("Notifications");
                if (unread.length)
                  api("notifications/read", {})
                    .then(refresh)
                    .catch((e) => setError(e.message));
              }}
            >
              <Bell size={20} />
              {(unread.length > 0 ||
                (admin && data.tickets.some((t) => !t.reply))) && (
                <b className="dot" />
              )}
            </button>
            <button className="account" onClick={() => open("Settings")}>
              <Avatar name={user.name} />
              <span>
                {user.name}
                <em>{roles[user.role]}</em>
              </span>
              <ChevronDown size={16} />
            </button>
          </div>
        </header>
        {/* Select the dashboard panel from the current view and account role. */}
        <div className="content">
          {!home && (
            <div className="row heading">
              <div>
                <h1>{view}</h1>
                {view === "Catalogue" && (
                  <p>Weekly online lessons · Malaysia time (UTC+8)</p>
                )}
                {view === "AI assistant" && (
                  <p>
                    English and Bahasa Melayu · Shared with your linked Telegram
                    account
                  </p>
                )}
                {view === "Payments" && (
                  <p>
                    {admin
                      ? "Check payment status and download receipts."
                      : "Open a record to pay or download your receipt."}
                  </p>
                )}
              </div>
              {!admin && ["Catalogue", "Enrolments"].includes(view) && (
                <Button onClick={() => enrol()}>
                  <Plus size={18} />
                  Enrol in classes
                </Button>
              )}
              {["Students", "My children"].includes(view) && (
                <Button onClick={() => edit()}>
                  <Plus size={17} />
                  Add child
                </Button>
              )}
              {admin && ["Students", "Enrolments"].includes(view) && (
                <Button variant="outline" onClick={() => remind()}>
                  Remind parent
                </Button>
              )}
              {view === "Knowledge base" && admin && (
                <div className="flex gap-2">
                  <Button
                    variant="outline"
                    onClick={() =>
                      run(() => api("knowledge/reindex", {}), "Reindexed")
                    }
                  >
                    Reindex
                  </Button>
                  <Button onClick={() => open("Add source")}>
                    <Plus size={17} />
                    Add source
                  </Button>
                </div>
              )}
              {(view === "Payments" || home) && (
                <Button
                  variant="outline"
                  onClick={() => run(async () => {}, "Updated")}
                >
                  <RefreshCw size={16} />
                  Refresh
                </Button>
              )}
            </div>
          )}
          {error && !modal && <p role="alert">{error}</p>}
          {/* Families and staff receive different home panels and staff-only tools. */}
          {home && (
            <Home
              key={user.id}
              {...familyProps}
              admin={admin}
              technical={superAdmin}
              demo={config.demo}
              mail={config.mail}
              busy={busy}
              run={run}
              renew={renew}
              remind={() => remind()}
            />
          )}
          {view === "Enrolments" && (
            <Renewals
              data={data}
              admin={admin}
              demo={config.demo}
              busy={busy}
              run={run}
              renew={renew}
            />
          )}
          {!admin && view === "Schedule" && <Family {...familyProps} full />}
          {(view === "Payments" || view === "Enrolments") && (
            <Records
              key={view}
              data={data}
              show={show}
              pay={view === "Payments"}
            />
          )}
          {["Students", "My children"].includes(view) && (
            <Students
              data={data}
              admin={admin}
              edit={edit}
              enrol={enrol}
              remind={remind}
            />
          )}
          {view === "Catalogue" && (
            <Catalogue
              data={data}
              admin={admin}
              enrol={(s) => enrol(undefined, s)}
              edit={(k, v) => {
                setEntry(v);
                setKind(k);
                open(
                  (v ? "Edit " : "New ") +
                    (
                      {
                        Subjects: "subject",
                        Classes: "class",
                        Plans: "plan",
                      } as Record<string, string>
                    )[k],
                );
              }}
            />
          )}
          {(view === "Knowledge base" || view === "FAQ") && (
            <div className="cards">
              {articles.map((a) => (
                <button
                  key={a.id}
                  className="card stack p-6 text-left"
                  onClick={() => {
                    setArticle(a);
                    open(admin ? "Knowledge source" : "FAQ");
                  }}
                >
                  <FileText className="text-primary" />
                  <h2>{a.title}</h2>
                  <p className="line-clamp-3">{a.body}</p>
                  <span className="link">
                    {admin ? "Read source" : "Read answer"}{" "}
                    <ArrowRight size={15} />
                  </span>
                </button>
              ))}
              {!articles.length && (
                <p>
                  {admin
                    ? "No published sources yet."
                    : "No FAQs available yet."}
                </p>
              )}
            </div>
          )}
          {view === "AI assistant" && (
            <Assistant
              key={user.id}
              config={config}
              refresh={refresh}
              staff={admin}
              pay={show}
              pending={pending}
            />
          )}
          {view === "Activity" && admin && (
            <ActivityPanel
              technical={superAdmin}
              data={data}
              run={run}
              busy={busy}
            />
          )}
          {view === "Support" && admin && (
            <section className="card p-6">
              {!data.tickets.length && <p>No questions yet.</p>}
              {data.tickets.map((t) => (
                <div className="stack border-b py-4" key={t.id}>
                  <b>{data.users.find((u) => u.id === t.owner)?.name}</b>
                  {t.question}
                  {t.reply ? (
                    <p>{t.reply}</p>
                  ) : (
                    <form
                      className="flex gap-2"
                      onSubmit={(e) => {
                        e.preventDefault();
                        const message = new FormData(e.currentTarget).get(
                          "reply",
                        );
                        run(
                          () => api("tickets/" + t.id, { message }),
                          "Reply sent to parent notifications",
                        );
                      }}
                    >
                      <input
                        name="reply"
                        required
                        placeholder="Write a reply…"
                      />
                      <Button disabled={busy}>Reply</Button>
                    </form>
                  )}
                </div>
              ))}
            </section>
          )}
          {view === "Accounts" && superAdmin && (
            <Accounts data={data} run={run} busy={busy} />
          )}
        </div>
      </main>
      {/* Dialog content is selected by modal name and shares the portal busy state. */}
      {modal && (
        <Dialog title={modal} close={() => !busy && open("")}>
          <fieldset disabled={busy} className="min-w-0">
            {modal === "Remind parent" && admin && (
              <ReminderForm
                parent={recipient}
                mail={config.mail}
                data={data}
                run={run}
                busy={busy}
              />
            )}
            {modal === "Review renewal" && !admin && (
              <ReviewRenewal
                reference={reference}
                data={data}
                booked={async (ref) => {
                  await refresh();
                  setView("Payments");
                  show(ref);
                }}
              />
            )}
            {modal === "Settings" && (
              <div className="stack">
                <h2>{user.name}</h2>
                <p>
                  {user.email} · {roles[user.role]}
                </p>
                <dl>
                  <div className="row">
                    <dt>Assistant</dt>
                    <dd>{config.engine}</dd>
                  </div>
                  <div className="row">
                    <dt>Payment provider</dt>
                    <dd>
                      {config.stripe
                        ? "Stripe sandbox"
                        : config.demo
                          ? "Demo simulation"
                          : "Unavailable"}
                    </dd>
                  </div>
                  <div className="row">
                    <dt>Telegram</dt>
                    <dd>
                      {user.telegram
                        ? "Linked"
                        : config.telegram
                          ? "Available"
                          : "Not configured"}
                    </dd>
                  </div>
                </dl>
                <Button variant="outline" asChild>
                  <a href="/chat" target="_blank" rel="noopener noreferrer">
                    Open public tuition chat
                  </a>
                </Button>
                {config.telegram && (
                  <Button
                    variant="outline"
                    onClick={() =>
                      run(async () => {
                        const r = await api(
                          "telegram",
                          {},
                          user.telegram ? "DELETE" : "POST",
                        );
                        if (r.url) window.location.assign(r.url);
                      })
                    }
                  >
                    {user.telegram ? "Unlink Telegram" : "Link Telegram"}
                  </Button>
                )}
                {config.demo && (
                  <>
                    <p>
                      Shared demonstration. Use fictional family records only.
                    </p>
                    <Button onClick={() => open("Switch demo role")}>
                      Switch demo role
                    </Button>
                  </>
                )}
                <Button variant="outline" onClick={logout}>
                  Sign out
                </Button>
              </div>
            )}
            {modal === "Switch demo role" && (
              <div className="stack">
                <p>
                  Explore the same fictional records as a parent, administrator
                  or super administrator.
                </p>
                {Object.entries(roles).map(([key, title]) => (
                  <Button
                    key={key}
                    variant="outline"
                    onClick={() =>
                      run(async () => {
                        await api("auth/demo?role=" + key, {});
                        go("Home");
                      })
                    }
                  >
                    {title}
                    {user.role === key && <Check size={16} />}
                  </Button>
                ))}
              </div>
            )}
            {modal === "Enrol in classes" && (
              <Wizard
                data={data}
                childId={child?.id}
                slot={slot}
                booked={async (ref) => {
                  await refresh();
                  show(ref);
                }}
              />
            )}
            {modal.startsWith("Booking") &&
              (selected ? (
                <Details item={selected} data={data} run={run} admin={admin} />
              ) : (
                <p>Booking unavailable. Check your family account.</p>
              ))}
            {["Add child", "Edit profile"].includes(modal) && (
              <ChildForm data={data} admin={admin} item={child} run={run} />
            )}
            {/^(Edit|New) (class|plan|subject)$/.test(modal) && (
              <CatalogueForm data={data} kind={kind} item={entry} run={run} />
            )}
            {modal === "Add source" && <ArticleForm run={run} />}
            {(modal === "Knowledge source" || modal === "FAQ") && article && (
              <div className="stack">
                <h2>{article.title}</h2>
                <p className="whitespace-pre-wrap">{article.body}</p>
                {admin && (
                  <Button
                    variant="outline"
                    onClick={() => open("Remove source?")}
                  >
                    Remove source
                  </Button>
                )}
              </div>
            )}
            {modal === "Remove source?" && article && (
              <Button
                variant="danger"
                onClick={() =>
                  run(
                    () =>
                      api(
                        "knowledge/documents/" + article.id,
                        undefined,
                        "DELETE",
                      ),
                    "Removed source",
                  )
                }
              >
                Confirm removal
              </Button>
            )}
            {modal === "Notifications" && (
              <>
                {admin && (
                  <button className="result" onClick={() => go("Support")}>
                    <Headphones size={17} />
                    {data.tickets.filter((t) => !t.reply).length} open support
                    requests
                  </button>
                )}
                {data.notifications.map((n) => (
                  <button
                    key={n.id}
                    className="result"
                    onClick={() =>
                      n.reference
                        ? !admin && n.message.includes("Continue next month?")
                          ? renew(n.reference)
                          : show(n.reference)
                        : open("")
                    }
                  >
                    <Clock3 size={17} />
                    <span>
                      {n.message}
                      <em>{new Date(n.created_at).toLocaleString()}</em>
                    </span>
                  </button>
                ))}
                {!admin && !data.notifications.length && (
                  <p>No activity yet.</p>
                )}
              </>
            )}
          </fieldset>
          {busy && <p>Saving…</p>}
          {error && <p role="alert">{error}</p>}
        </Dialog>
      )}
      {notice && (
        <div className="notice" role="status">
          {notice}
        </div>
      )}
    </div>
  );
}
