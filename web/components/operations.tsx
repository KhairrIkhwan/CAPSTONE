import { useState, useEffect } from "react";
import { Mail, Plus, Send, ShieldCheck, StickyNote } from "lucide-react";
import { api, roles, type Data, type Run, type User } from "@/lib/data";
import { Button } from "./ui/button";
import { Avatar } from "./dashboard";

type Props = { data: Data; run: Run; busy: boolean };
const time = (s: string) =>
  new Date(s).toLocaleString("en-MY", {
    timeZone: "Asia/Kuala_Lumpur",
    dateStyle: "medium",
    timeStyle: "short",
  });

export function ReminderForm({
  data,
  run,
  parent,
  mail,
}: Props & { parent: string; mail: string }) {
  const [query, setQuery] = useState("");
  const [recipient, setRecipient] = useState(parent);
  const people = data.users.filter(
    (u) =>
      u.role === "parent" &&
      u.enabled &&
      u.verified &&
      [
        u.name,
        u.email,
        ...data.students.filter((s) => s.owner === u.id).map((s) => s.name),
      ]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
  );
  return (
    <form
      className="stack"
      onSubmit={(e) => {
        e.preventDefault();
        const message = new FormData(e.currentTarget).get("message");
        run(
          () => api("parents/" + recipient + "/remind", { message }),
          mail === "not configured"
            ? "Portal notice sent. Email is not configured."
            : "Portal notice sent and email queued.",
        );
      }}
    >
      <label>
        Find a family
        <input
          type="search"
          placeholder="Student, parent or email"
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setRecipient("");
          }}
        />
      </label>
      <label>
        Parent account
        <select
          required
          value={recipient}
          onChange={(e) => setRecipient(e.target.value)}
        >
          <option value="">Choose a parent</option>
          {people.map((u) => (
            <option value={u.id} key={u.id}>
              {u.name} · {u.email}
            </option>
          ))}
        </select>
      </label>
      <label>
        Message
        <textarea
          required
          name="message"
          maxLength={500}
          placeholder="Hi! Please check this week’s class schedule."
        />
      </label>
      <p>
        {mail === "Mailpit"
          ? "Demo mail goes to the local Mailpit inbox only."
          : mail === "SMTP"
            ? "A copy will go to the parent’s registered email."
            : "Email is not configured. Only the portal notice will arrive."}
      </p>
      <Button disabled={!recipient}>
        <Send size={16} />
        {mail === "not configured"
          ? "Send portal reminder"
          : "Send email & portal reminder"}
      </Button>
    </form>
  );
}

export function Accounts({ data, run, busy }: Props) {
  const [editing, setEditing] = useState<User | "new">();
  const [query, setQuery] = useState("");
  const person = editing === "new" ? undefined : editing;
  return (
    <>
      <div className="row">
        <input
          className="max-w-md"
          type="search"
          placeholder="Search accounts"
          onChange={(e) => setQuery(e.target.value)}
        />
        <Button onClick={() => setEditing("new")}>
          <Plus size={16} />
          Add account
        </Button>
      </div>
      {editing && (
        <form
          key={person?.id || "new"}
          className="card stack p-6"
          onSubmit={(e) => {
            e.preventDefault();
            const fields = Object.fromEntries(new FormData(e.currentTarget));
            run(async () => {
              await api(
                person ? "users/" + person.id : "users",
                fields,
                person ? "PATCH" : "POST",
              );
              setEditing(undefined);
            }, "Account saved");
          }}
        >
          <h2>{person ? "Edit " + person.email : "Create account"}</h2>
          <div className="cards">
            <label>
              Full name
              <input
                name="name"
                required
                minLength={2}
                maxLength={70}
                defaultValue={person?.name}
              />
            </label>
            <label>
              Role
              <select name="role" defaultValue={person?.role}>
                <option value="parent">Parent</option>
                <option value="admin">Admin</option>
              </select>
            </label>
            {!person && (
              <>
                <label>
                  Verified email
                  <input required type="email" name="email" />
                </label>
                <label>
                  Password
                  <input
                    required
                    type="password"
                    minLength={8}
                    maxLength={128}
                    name="password"
                    autoComplete="new-password"
                  />
                </label>
                <p>
                  Confirm the address with the account holder before granting
                  access. No password is emailed.
                </p>
              </>
            )}
          </div>
          <div className="flex gap-2">
            <Button disabled={busy}>Save account</Button>
            <Button
              type="button"
              variant="outline"
              onClick={() => setEditing(undefined)}
            >
              Cancel
            </Button>
          </div>
        </form>
      )}
      <section className="card p-5">
        {data.users
          .filter((u) =>
            [u.name, u.email]
              .join(" ")
              .toLowerCase()
              .includes(query.toLowerCase()),
          )
          .map((u) => {
            const protectedUser =
              u.role === "super_admin" || u.email.endsWith("@demo.invalid");
            return (
              <div key={u.id} className="row flex-wrap py-3 border-b">
                <div className="flex items-center gap-3 min-w-0">
                  <Avatar name={u.name} />
                  <div className="break-all">
                    {u.name}
                    <em>
                      {u.email} · {roles[u.role]}{" "}
                      {!u.enabled && "· Access removed"}
                    </em>
                  </div>
                </div>
                {protectedUser ? (
                  <span className="tag">Protected</span>
                ) : (
                  <div className="flex gap-2">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => {
                        setEditing(u);
                        window.scrollTo(0, 0);
                      }}
                    >
                      Edit
                    </Button>
                    <Button
                      size="sm"
                      disabled={busy}
                      variant={u.enabled ? "danger" : "soft"}
                      onClick={() => {
                        if (
                          confirm(
                            (u.enabled
                              ? "Remove access for "
                              : "Restore access for ") +
                              u.email +
                              "? Family records will be kept.",
                          )
                        )
                          run(
                            () =>
                              api(
                                "users/" + u.id,
                                { enabled: !u.enabled },
                                "PATCH",
                              ),
                            "Access updated",
                          );
                      }}
                    >
                      {u.enabled ? "Remove access" : "Restore access"}
                    </Button>
                  </div>
                )}
              </div>
            );
          })}
      </section>
    </>
  );
}

type Usage = {
  total: number;
  priced: number;
  tokens: number;
  turns: number;
  metered: number;
  unpriced: number;
  models: string[];
  rates: { model: string; prompt: number; cached: number; output: number }[];
  runs: {
    created_at: string;
    owner: string;
    channel: string;
    mode: string;
    ms: number;
    tokens: number;
    usage: Record<
      string,
      { prompt: number; cached: number; output: number }
    > | null;
    cost: number | null;
    reference?: string;
  }[];
};

function Diagnostics({ data, run, busy }: Props) {
  const [month, setMonth] = useState(
    new Date(Date.now() + 28800000).toISOString().slice(0, 7),
  );
  const [report, setReport] = useState<Usage>();
  const [model, setModel] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    if (!month) return;
    setReport(undefined);
    setError("");
    api<Usage>("activity/usage?month=" + month)
      .then((r) => {
        if (active) {
          setReport(r);
          setModel(r.models[0]);
        }
      })
      .catch((e) => {
        if (active) setError(e.message);
      });
    return () => {
      active = false;
    };
  }, [month, data.events[0]?.id]);
  const rate = report?.rates.find((r) => r.model === model);
  return (
    <section className="card stack p-5">
      <div className="row flex-wrap">
        <h2 className="flex items-center gap-2">
          <ShieldCheck size={19} />
          Assistant activity
        </h2>
        <input
          type="month"
          className="max-w-48"
          aria-label="Usage month"
          min="2000-01"
          max="2099-12"
          value={month}
          onChange={(e) => {
            if (e.target.value) setMonth(e.target.value);
          }}
        />
      </div>
      {error && <p role="alert">{error}</p>}
      {report && (
        <>
          <div className="stats">
            {[
              ["Signed-in turns", report.turns],
              ["Turns with usage", report.metered],
              ["Reported tokens", report.tokens],
              [
                "Estimated USD",
                report.priced ? "$" + report.total.toFixed(6) : "—",
              ],
            ].map(([label, n]) => (
              <div className="metric rounded-2xl bg-indigo-50" key={label}>
                {label}
                <strong className="block mt-2">{n}</strong>
              </div>
            ))}
          </div>
          <p>
            Monthly totals use current model rates. {report.unpriced} turns lack
            a rate or token breakdown. Guest chats, embeddings and calls without
            provider usage are excluded.
          </p>
          <details open={report.unpriced > 0}>
            <summary className="font-semibold text-primary">
              Reporting rates · USD per million tokens
            </summary>
            <form
              className="mt-4 stack"
              onSubmit={(e) => {
                e.preventDefault();
                const fields = Object.fromEntries(
                  new FormData(e.currentTarget),
                );
                run(
                  () => api("activity/rates", fields),
                  "Reporting rates saved",
                );
              }}
            >
              <label>
                Model
                <select
                  name="model"
                  value={model}
                  onChange={(e) => setModel(e.target.value)}
                >
                  {report.models.map((m) => (
                    <option key={m}>{m}</option>
                  ))}
                </select>
              </label>
              <div className="cards" key={model}>
                {(["prompt", "cached", "output"] as const).map((k, i) => (
                  <label key={k}>
                    {["Input", "Cached input", "Output"][i]}
                    <input
                      name={k}
                      type="number"
                      step="any"
                      min={0}
                      required
                      defaultValue={rate?.[k]}
                    />
                  </label>
                ))}
              </div>
              <Button className="self-start" disabled={busy}>
                Save rates
              </Button>
            </form>
          </details>
          <div className="overflow-auto">
            <table>
              <thead>
                <tr>
                  {[
                    "Latest 100 · MYT",
                    "Account",
                    "Channel / action",
                    "Model · input / cached / output",
                    "Est. USD",
                    "Latency",
                    "Reference",
                  ].map((h) => (
                    <th key={h}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {report.runs.map((r, i) => (
                  <tr key={i}>
                    <td>{time(r.created_at)}</td>
                    <td>{data.users.find((u) => u.id === r.owner)?.email}</td>
                    <td>
                      {r.channel} · {r.mode}
                    </td>
                    <td>
                      {Object.entries(r.usage || {}).map(([name, c]) => (
                        <div key={name}>
                          {name} · {c.prompt} / {c.cached} / {c.output}
                        </div>
                      ))}
                      {!Object.keys(r.usage || {}).length &&
                        (r.tokens ? r.tokens + " tokens" : "—")}
                    </td>
                    <td>{r.cost?.toFixed(6) ?? "—"}</td>
                    <td>{r.ms} ms</td>
                    <td>{r.reference || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!report.turns && (
              <p className="empty">No signed-in chats this month.</p>
            )}
          </div>
        </>
      )}
    </section>
  );
}

export function ActivityPanel(props: Props & { technical: boolean }) {
  const { data, run, busy, technical } = props;
  return (
    <>
      <form
        className="card p-5 stack"
        onSubmit={(e) => {
          e.preventDefault();
          const form = e.currentTarget;
          run(async () => {
            await api("activity/notes", Object.fromEntries(new FormData(form)));
            form.reset();
          }, "Staff note added");
        }}
      >
        <h2 className="flex gap-2 items-center">
          <StickyNote size={18} />
          Add a staff note
        </h2>
        <div className="flex gap-3 flex-wrap">
          <input
            className="grow basis-56"
            name="message"
            maxLength={280}
            required
            placeholder="Short comment for staff only…"
            aria-label="Staff comment"
          />
          <input
            name="reference"
            className="sm:max-w-52"
            placeholder="EF reference (optional)"
            aria-label="Booking reference"
          />
          <Button disabled={busy}>Add note</Button>
        </div>
      </form>
      {technical && <Diagnostics {...props} />}
      <section className="card p-5 max-h-[460px] overflow-y-auto">
        <h2>{technical ? "Audit log" : "Staff notes"}</h2>
        {data.events.map((e) => (
          <div key={e.id} className="py-3 border-b break-words">
            {e.reference} {e.description}
            <em>
              {data.users.find((u) => u.id === e.actor)?.name} ·{" "}
              {time(e.created_at)} MYT
            </em>
          </div>
        ))}
        {!data.events.length && <p className="empty">No notes yet.</p>}
      </section>
      <section className="card p-5 max-h-[400px] overflow-y-auto">
        <h2 className="flex gap-2 items-center">
          <Mail size={18} />
          Recent parent emails
        </h2>
        {data.outbox.map((n) => (
          <div className="row flex-wrap py-3 border-b" key={n.id}>
            <div className="break-all">
              {data.users.find((u) => u.id === n.owner)?.email}
              <em>
                {n.reference || "Staff reminder"} · {time(n.created_at)}
              </em>
            </div>
            <span className="tag">{n.email_status}</span>
          </div>
        ))}
        {!data.outbox.length && (
          <p className="empty">No messages queued yet.</p>
        )}
      </section>
    </>
  );
}
