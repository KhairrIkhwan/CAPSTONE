import { useState } from "react";
import { BellRing } from "lucide-react";
import { api, type Data, type Run } from "@/lib/data";
import { Button } from "./ui/button";

const localTime = (value: string) =>
  new Date(value).toLocaleString("en-MY", {
    timeZone: "Asia/Kuala_Lumpur",
    dateStyle: "medium",
    timeStyle: "short",
  });

export default function Renewals({
  data,
  admin,
  demo,
  busy,
  run,
}: {
  data: Data;
  admin: boolean;
  demo: boolean;
  busy: boolean;
  run: Run;
}) {
  const [filter, setFilter] = useState("");
  const records = new Map(data.enrolments.map((e) => [e.reference, e]));
  const families = new Map(data.users.map((u) => [u.id, u]));
  const items = data.renewals ?? [];
  if (!items.length && !admin) return null;
  const query = filter.trim().toLowerCase();
  const rows = items.filter((r) => {
    const e = records.get(r.reference);
    const parent = e && families.get(e.owner);
    return (
      !admin ||
      !query ||
      [r.reference, parent?.name, parent?.email, e?.snapshot.name].some(
        (value) => value?.toLowerCase().includes(query),
      )
    );
  });

  return (
    <section
      aria-label="Subscription renewals"
      className="card overflow-hidden"
    >
      <div className="tabletitle flex flex-wrap gap-3 items-center justify-between">
        <h2 className="flex gap-2 items-center">
          <BellRing className="text-primary" size={18} />
          {admin ? "Subscription renewals" : "Continue tuition next month?"}
        </h2>
        {admin && (
          <input
            type="search"
            aria-label="Filter renewals"
            placeholder="Parent, child or EF reference"
            className="max-w-xs"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          />
        )}
      </div>
      <p className="px-5 pb-3 text-sm text-slate-600">
        {admin
          ? "Parents receive a portal notice and an email seven days before expiry. A manual reminder replaces the scheduled one."
          : "Tell us your preference. Your current lessons stay the same and you won’t be charged automatically."}
        {admin && demo && " Test reminders are listed separately. Check the scheduled time for each payment."}
      </p>
      <div className={admin ? "max-h-96 overflow-y-auto" : ""}>
        {!rows.length && (
          <p className="border-t p-5">No matching active subscriptions.</p>
        )}
        {rows.map((r) => {
          const e = records.get(r.reference);
          if (!e) return null;
          const parent = families.get(e.owner);
          const path = "renewals/" + r.reference;
          const reply = (choice: "continue" | "stop") =>
            run(
              () =>
                api(path + "/reply?test=" + r.test + "&decision=" + choice, {}),
              "Preference saved.",
            );
          const notify = (test: boolean) =>
            run(
              () => api(path + "/notify?test=" + test, {}),
              test
                ? "Test scheduled in three minutes."
                : "Portal reminder sent. Check email status here.",
            );
          return (
            <div
              key={r.reference + String(r.test)}
              className="flex flex-wrap items-center justify-between gap-3 border-t px-5 py-4"
            >
              <div className="space-y-1 text-sm">
                <div className="font-semibold">
                  {r.test && <span className="tag mr-2">Test</span>}
                  {e.snapshot.name} · {e.snapshot.plan} · {r.reference}
                </div>
                {admin && (
                  <div>
                    {parent?.name} · {parent?.email}
                  </div>
                )}
                <div>Ends {localTime(r.end)} MYT</div>
                {admin && (
                  <div className="text-slate-600">
                    {r.notified
                      ? "Portal notified " + localTime(r.notified)
                      : r.due && "Scheduled " + localTime(r.due)}
                    {" · Email " + r.email_status}
                  </div>
                )}
                {r.decision && (
                  <div role="status" className="font-medium text-indigo-700">
                    {r.test ? "Test preference" : "Preference"} ·{" "}
                    {r.decision === "continue"
                      ? "Continue next month"
                      : "Stop after this month"}
                  </div>
                )}
              </div>
              <fieldset disabled={busy} className="flex flex-wrap gap-2">
                {admin ? (
                  <>
                    {!r.test && !r.decision && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => notify(false)}
                      >
                        {r.notified ? "Send again" : "Send reminder"}
                      </Button>
                    )}
                    {demo &&
                      !r.test &&
                      !items.some(
                        (item) => item.reference === r.reference && item.test,
                      ) && (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => notify(true)}
                        >
                          Schedule 3-min test
                        </Button>
                      )}
                    {demo && r.test && r.notified && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => notify(true)}
                      >
                        Repeat 3-min test
                      </Button>
                    )}
                  </>
                ) : (
                  <>
                    <Button
                      disabled={r.decision === "continue"}
                      size="sm"
                      onClick={() => reply("continue")}
                    >
                      Continue next month
                    </Button>
                    <Button
                      disabled={r.decision === "stop"}
                      variant="outline"
                      size="sm"
                      onClick={() => reply("stop")}
                    >
                      Stop after this month
                    </Button>
                  </>
                )}
              </fieldset>
            </div>
          );
        })}
      </div>
    </section>
  );
}
