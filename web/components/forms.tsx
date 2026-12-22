/** Reusable family, enrolment, catalogue, and knowledge-source forms. */

import { useState, FormEvent } from "react";
import {
  Check,
  Download,
  ChevronRight,
  ArrowRight,
  Clock3,
} from "lucide-react";
import {
  Data,
  Child,
  Slot,
  Subject,
  Plan,
  Run,
  Enrolment,
  Summary,
  api,
  days,
  label,
  money,
  date,
} from "@/lib/data";
import { Button } from "./ui/button";
export const years = [1, 2, 3, 4, 5, 6];
/** Render the supported school years in the same order used by the API. */
export function Year({ year = 5 }: { year?: number }) {
  return (
    <label>
      School year
      <select name="year" defaultValue={year}>
        {years.map((n) => (
          <option key={n} value={n}>
            Year {n}
          </option>
        ))}
      </select>
    </label>
  );
}
export function ChildForm({
  data,
  admin,
  item,
  run,
}: {
  data: Data;
  admin: boolean;
  item?: Child;
  run: Run;
}) {
  // Submit only the profile fields accepted by the student endpoint.
  const [remove, setRemove] = useState(false);
  return (
    <form
      className="stack"
      onSubmit={(e) => {
        e.preventDefault();
        const info = Object.fromEntries(new FormData(e.currentTarget));
        run(
          () =>
            api(
              item ? "students/" + item.id : "students",
              info,
              item ? "PATCH" : "POST",
            ),
          "Profile saved",
        );
      }}
    >
      {admin && !item && (
        <label>
          Parent
          <select name="owner" required>
            <option value="">Select a family</option>
            {data.users
              .filter((x) => x.role === "parent" && x.enabled)
              .map((x) => (
                <option value={x.id} key={x.id}>
                  {x.name} · {x.email}
                </option>
              ))}
          </select>
        </label>
      )}
      <label>
        Child’s name
        <input
          required
          name="name"
          minLength={2}
          maxLength={70}
          defaultValue={item?.name}
        />
      </label>
      <Year year={item?.year} />
      <Button>Save profile</Button>
      {item && (
        <Button
          type="button"
          variant={remove ? "danger" : "outline"}
          onClick={() =>
            remove
              ? run(
                  () => api("students/" + item.id, undefined, "DELETE"),
                  "Profile archived",
                )
              : setRemove(true)
          }
        >
          {remove ? "Confirm archive" : "Archive profile"}
        </Button>
      )}
    </form>
  );
}
export function SummaryCard({ s }: { s: Summary }) {
  // Render the server-calculated snapshot shown before the parent confirms a booking.
  return (
    <div className="stack summary">
      <div className="row">
        <h2>{s.name}</h2>Year {s.year}
      </div>
      {s.classes.map((c) => (
        <div key={c.id} className="row">
          <div>
            <b>{c.name}</b>
            <em>{c.tutor}</em>
          </div>
          <span>
            {days[c.day]} · {c.start}
          </span>
        </div>
      ))}
      <div className="row border-t pt-4">
        <b>{s.plan} · One month</b>
        <h2>{money(s.amount)}</h2>
      </div>
    </div>
  );
}
export function Wizard({
  data,
  childId,
  slot,
  booked,
}: {
  data: Data;
  childId?: string;
  slot?: Slot;
  booked: (ref: string) => Promise<void>;
}) {
  // First request a fresh quote, then submit that quote to reserve the selected seats.
  const [student, setStudent] = useState(
    childId ||
      data.students.find((s) => !slot || s.year === slot.year)?.id ||
      "",
  );
  const [classes, setClasses] = useState<string[]>(slot ? [slot.id] : []);
  const [plan, setPlan] = useState("");
  const [preview, setPreview] = useState<Summary>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [key] = useState(() => crypto.randomUUID());
  const child = data.students.find((s) => s.id === student);
  const subjects = classes.map(
    (k) => data.classes.find((c) => c.id === k)!.subject,
  );
  const live = data.classes.filter((c) => c.year === child?.year);
  async function submit(e: FormEvent) {
    // The quote binds the displayed price and class details to the current server checks.
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const info = { student, plan, classes };
      if (!preview) setPreview(await api("enrolments/quote", info));
      else {
        const r = await api("enrolments", {
          ...info,
          quote: preview.quote,
          request_key: key,
        });
        await booked(r.reference);
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="stack" onSubmit={submit}>
      {preview ? (
        <>
          <SummaryCard s={preview} />
          <p>
            Confirm to hold these seats for payment. Your enrolment is confirmed
            once the payment is verified.
          </p>
        </>
      ) : (
        <>
          <label>
            Child
            <select
              value={student}
              required
              onChange={(e) => {
                setStudent(e.target.value);
                setClasses([]);
                setPlan("");
              }}
            >
              <option value="">Choose a profile</option>
              {data.students.map((s) => (
                <option value={s.id} key={s.id}>
                  {s.name} · Year {s.year}
                </option>
              ))}
            </select>
          </label>
          <div>
            <h3>Weekly classes</h3>
            <em>60 minutes per class · Malaysia time</em>
          </div>
          <div className="space-y-2">
            {live.map((c) => {
              const s = data.subjects.find((x) => x.id === c.subject)!;
              const selected = classes.includes(c.id);
              return (
                <button
                  key={c.id}
                  disabled={c.available < 1}
                  type="button"
                  className={"option " + (selected ? "picked" : "")}
                  aria-pressed={selected}
                  onClick={() => {
                    setPlan("");
                    setClasses(
                      selected
                        ? classes.filter((id) => id !== c.id)
                        : [
                            ...classes.filter(
                              (k) =>
                                data.classes.find((x) => x.id === k)
                                  ?.subject !== c.subject,
                            ),
                            c.id,
                          ],
                    );
                  }}
                >
                  <span>
                    {s.name}
                    <em>
                      {days[c.day]} · {c.start} · {c.tutor}
                    </em>
                  </span>
                  {selected ? <Check size={18} /> : <em>{c.available} left</em>}
                </button>
              );
            })}
            {!live.length && <p>No matching classes for this year.</p>}
          </div>
          <h3>Monthly plan</h3>
          <div className="plan-grid">
            {data.plans.map((p) => (
              <button
                type="button"
                key={p.id}
                disabled={
                  subjects.length > p.limit ||
                  !subjects.every((id) => p.subjects.includes(id))
                }
                onClick={() => setPlan(p.id)}
                className={"option " + (p.id === plan ? "picked" : "")}
              >
                <span>
                  {p.name}
                  <b>{money(p.price)}</b>
                  <em>Up to {p.limit} subjects</em>
                </span>
              </button>
            ))}
          </div>
        </>
      )}
      {error && <p role="alert">{error}</p>}
      <Button disabled={busy || !classes.length || !plan || !student}>
        {preview ? "Confirm and continue" : "Review booking"}
        <ChevronRight size={17} />
      </Button>
      {preview && (
        <Button
          type="button"
          variant="outline"
          disabled={busy}
          onClick={() => {
            setPreview(undefined);
            setError("");
          }}
        >
          Revise selection
        </Button>
      )}
    </form>
  );
}

export function Details({
  item: e,
  data,
  run,
  admin,
}: {
  item: Enrolment;
  data: Data;
  run: Run;
  admin: boolean;
}) {
  // Keep payment actions and receipt access tied to the selected enrolment's state.
  const p = data.payments.find((p) => p.enrolment === e.id)!;
  const [action, setAction] = useState("");
  const path = "enrolments/" + e.reference + "/";
  const [receiptBusy, setReceiptBusy] = useState(false);
  const [receiptError, setReceiptError] = useState("");
  async function receipt() {
    // Refresh an expired session once, then download only an actual PDF response.
    if (receiptBusy) return;
    setReceiptBusy(true);
    setReceiptError("");
    try {
      const url = "/api/v1/" + path + "receipt";
      let response = await fetch(url, { cache: "no-store" });
      if (response.status === 401) {
        await api("auth/refresh", {});
        response = await fetch(url, { cache: "no-store" });
      }
      if (!response.ok || !response.headers.get("content-type")?.startsWith("application/pdf")) {
        throw new Error("Receipt unavailable. Please try again.");
      }
      const objectUrl = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = objectUrl;
      link.download = e.reference + "-receipt.pdf";
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
    } catch (error) {
      setReceiptError(error instanceof Error ? error.message : "Receipt download failed.");
    } finally {
      setReceiptBusy(false);
    }
  }
  return (
    <div className="stack">
      <div className="row">
        <span className="tag">{label(e.status)}</span>
        <em>{date(e.created_at)}</em>
      </div>
      {e.term_start && <p className="tag">Renewal · Next month starts {date(e.term_start)}</p>}
      <SummaryCard s={e.snapshot} />
      {p.status === "PAID" && p.paid_at && (
        <Button variant="outline" onClick={receipt} disabled={receiptBusy}>
          <Download size={16} />
          {receiptBusy ? "Downloading…" : "Download receipt"}
        </Button>
      )}
      {receiptError && <p role="alert">{receiptError}</p>}
      {admin && e.status === "CONFIRMED" && !action && (
        <Button onClick={() => setAction("complete")}>
          Mark tuition completed
        </Button>
      )}
      {e.status === "PENDING_PAYMENT" && (
        <>
          <p className="flex items-center gap-2">
            <Clock3 size={16} />
            Reserved until {new Date(e.expires).toLocaleString()}
          </p>
          {!admin && !action && (
            <>
              {p.channel === "Demo" ? (
                <>
                  <Button
                    onClick={() =>
                      run(
                        () => api("payments/" + e.reference + "/simulate", {}),
                        "Payment simulated. Enrolment confirmed.",
                      )
                    }
                  >
                    Simulate payment · {money(p.amount)}
                  </Button>
                  <Button
                    variant="outline"
                    onClick={() =>
                      run(
                        () =>
                          api(
                            "payments/" + e.reference + "/simulate?fail=true",
                            {},
                          ),
                        e.renewal_of ? "Renewal failed. Existing classes unchanged." : "Payment failed. Seats released.",
                      )
                    }
                  >
                    Simulate failed payment
                  </Button>
                </>
              ) : (
                <Button
                  onClick={() =>
                    run(async () => {
                      const { url } = await api("payments/checkout", {
                        reference: e.reference,
                      });
                      location.assign(url);
                    })
                  }
                >
                  Stripe sandbox checkout
                  <ArrowRight size={16} />
                </Button>
              )}
              <button className="link" onClick={() => setAction("cancel")}>
                Cancel reservation
              </button>
            </>
          )}
        </>
      )}
      {action && (
        <>
          <p>{e.renewal_of && action === "cancel" ? "This cancels the renewal only. Your current classes stay the same." : "This will release the reserved seats."}</p>
          <Button
            variant="danger"
            onClick={() =>
              run(() => api(path + action, {}), "Enrolment updated")
            }
          >
            Confirm {action === "cancel" ? "cancellation" : "completion"}
          </Button>
          <Button variant="outline" onClick={() => setAction("")}>
            Go back
          </Button>
        </>
      )}
    </div>
  );
}
export type Entry = Slot | Subject | Plan;
/** Staff editor for a subject, weekly class, or monthly plan. */
export function CatalogueForm({
  data,
  kind,
  item,
  run,
}: {
  data: Data;
  kind: string;
  item?: Entry;
  run: Run;
}) {
  const slot = item as Slot | undefined,
    plan = item as Plan | undefined,
    subject = item as Subject | undefined;
  return (
    <form
      className="stack"
      onSubmit={(e) => {
        e.preventDefault();
        const form = new FormData(e.currentTarget);
        const payload = {
          ...Object.fromEntries(form),
          active: form.has("active"),
          ...(kind === "Plans" ? { subjects: form.getAll("subjects") } : {}),
        };
        run(
          () =>
            api(
              kind.toLowerCase() + (item ? "/" + item.id : ""),
              payload,
              item ? "PATCH" : "POST",
            ),
          "Catalogue updated",
        );
      }}
    >
      {kind === "Classes" ? (
        <>
          <label>
            Subject
            <select name="subject" required defaultValue={slot?.subject}>
              {data.subjects.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </label>
          <Year year={slot?.year} />
          <label>
            Tutor
            <input name="tutor" defaultValue={slot?.tutor} required />
          </label>
          <div className="grid grid-cols-2 gap-3">
            <label>
              Day
              <select name="day" defaultValue={slot?.day}>
                {days.map((d, i) => (
                  <option value={i} key={d}>
                    {d}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Start (MYT)
              <input
                name="start"
                required
                type="time"
                defaultValue={slot?.start}
              />
            </label>
          </div>
          <label>
            Capacity
            <input
              type="number"
              min={1}
              name="capacity"
              required
              defaultValue={slot?.capacity || 16}
            />
          </label>
        </>
      ) : (
        <>
          <label>
            Name
            <input name="name" required defaultValue={plan?.name} />
          </label>
          {kind === "Plans" ? (
            <>
              <label>
                Monthly price (RM)
                <input
                  type="number"
                  min={2}
                  name="price"
                  required
                  defaultValue={plan?.price}
                />
              </label>
              <label>
                Subject limit
                <input
                  name="limit"
                  type="number"
                  min={1}
                  required
                  defaultValue={plan?.limit}
                />
              </label>
              <h3>Eligible subjects</h3>
              {data.subjects.map((s) => (
                <label key={s.id}>
                  <input
                    type="checkbox"
                    value={s.id}
                    name="subjects"
                    defaultChecked={plan ? plan.subjects.includes(s.id) : true}
                  />{" "}
                  {s.name}
                </label>
              ))}
            </>
          ) : (
            <label>
              Malay name
              <input name="malay" required defaultValue={subject?.malay} />
            </label>
          )}
        </>
      )}
      <label>
        <input
          name="active"
          type="checkbox"
          defaultChecked={item?.active ?? true}
        />{" "}
        Visible to families
      </label>
      <Button>Save changes</Button>
    </form>
  );
}
export function ArticleForm({ run }: { run: Run }) {
  // Upload the knowledge source as multipart form data so the browser sets its boundary.
  return (
    <form
      className="stack"
      onSubmit={(e) => {
        e.preventDefault();
        const body = new FormData(e.currentTarget);
        if (!(body.get("file") as File).size) body.delete("file");
        run(() => api("knowledge/documents", body), "Source published");
      }}
    >
      <label>
        Title
        <input name="title" required />
      </label>
      <label>
        Article text
        <textarea name="body" rows={6} />
      </label>
      <label>
        Or upload a PDF, TXT or Markdown file
        <input type="file" name="file" accept=".pdf,.txt,.md" />
      </label>
      <p>
        All families can read published material. Exclude personal records. An
        uploaded file replaces typed text.
      </p>
      <label className="flex items-center gap-2">
        <input type="checkbox" name="public" value="true" className="!w-auto" />
        Also publish to anonymous guest chat
      </label>
      <Button>Publish source</Button>
    </form>
  );
}
