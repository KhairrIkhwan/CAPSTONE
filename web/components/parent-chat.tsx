import { useEffect, useState, type ReactNode } from "react";
import { api, Config, Data, User } from "@/lib/data";
import { Dialog } from "./ui/dialog";
import Assistant from "./assistant";
import { ChildForm, Details } from "./forms";
import { Button } from "./ui/button";

export default function ParentChat({
  user,
  config,
  previous,
  onReset,
  onLogout,
}: {
  user: User;
  config: Config;
  previous: ReactNode;
  onReset: () => void;
  onLogout: () => void;
}) {
  const [data, setData] = useState<Data>();
  const [reference, setReference] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function refresh() {
    setData(await api<Data>("workspace"));
  }
  useEffect(() => {
    refresh().catch((e) => setError(e.message));
  }, [user.id]);

  async function run(job: () => Promise<unknown>, message = "") {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await job();
      await refresh();
      setNotice(message);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  function showPayment(ref: string) {
    setNotice("");
    setError("");
    setReference(ref);
  }
  const selected = data?.enrolments.find((e) => e.reference === reference);
  return (
    <main className="min-h-screen p-4 sm:p-10 max-w-6xl mx-auto space-y-4">
      <header className="row flex-wrap gap-2 chat-head">
        <div>
          <h1>EduFlow tuition chat</h1>
          <p>
            Signed in as {user.name} · {user.email}
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" asChild>
            <a href="/">Open Parent Portal</a>
          </Button>
          <Button
            variant="outline"
            disabled={busy}
            onClick={async () => {
              try {
                await api("auth/logout", {});
                onLogout();
              } catch (e) {
                setError((e as Error).message);
              }
            }}
          >
            Sign out
          </Button>
        </div>
      </header>
      <Assistant
        config={config}
        staff={false}
        previous={previous}
        onReset={onReset}
        refresh={refresh}
        pending={
          data?.enrolments
            .filter((e) => e.status === "PENDING_PAYMENT")
            .map((e) => e.reference) || []
        }
        pay={showPayment}
      />
      {data && (
        <section className="card stack p-4">
          <details>
            <summary>My children ({data.students.length})</summary>
            <fieldset disabled={busy}>
              <details>
                <summary>Add a child</summary>
                <ChildForm data={data} admin={false} run={run} />
              </details>
            </fieldset>
            {data.students.map((s) => (
              <p key={s.id}>
                {s.name} · Year {s.year}
              </p>
            ))}
          </details>
          {!!data.enrolments.length && (
            <>
              <h2>My enrolments and payments</h2>
              <div className="flex flex-wrap gap-2">
                {data.enrolments.map((e) => (
                  <Button
                    key={e.id}
                    variant="outline"
                    onClick={() => showPayment(e.reference)}
                  >
                    {e.reference} · {e.status}
                  </Button>
                ))}
              </div>
            </>
          )}
          {selected && (
            <Dialog
              title={
                (selected.status === "PENDING_PAYMENT"
                  ? "Payment"
                  : "Enrolment") +
                " · " +
                selected.reference
              }
              close={() => {
                if (!busy) showPayment("");
              }}
            >
              <fieldset disabled={busy} aria-busy={busy}>
                <Details
                  key={selected.id}
                  item={selected}
                  data={data}
                  admin={false}
                  run={run}
                />
              </fieldset>
              {notice && (
                <p className="mt-3 text-emerald-800" role="status">
                  {notice}
                </p>
              )}
              {error && <p role="alert">{error}</p>}
              <Button
                className="mt-4"
                variant="outline"
                disabled={busy}
                onClick={() => showPayment("")}
              >
                Back to chat
              </Button>
            </Dialog>
          )}
        </section>
      )}
      {!selected && error && <p role="alert">{error}</p>}
    </main>
  );
}
