/** Signed-in chat UI for persisted answers, citations, recommendations, and booking confirmation. */

import { useState, useEffect, useRef } from "react";
import { Sparkles, Plus, BookOpen, Send, ArrowRight, Clock } from "lucide-react";
import { api, Config, Summary, days } from "@/lib/data";
import { Button } from "./ui/button";
// A transcript item contains one persisted exchange and any cited knowledge passages.
type Message = {
  id: string;
  answer: string;
  question: string;
  mode: string;
  reference?: string;
  citations: { title: string; text: string }[];
};
export default function Assistant({
  staff,
  config,
  refresh,
  pay,
  pending,
  previous,
  onReset,
}: {
  staff: boolean;
  config: Config;
  refresh: () => Promise<void>;
  pay: (s: string) => void;
  pending: string[];
  previous?: React.ReactNode;
  onReset?: () => void;
}) {
  // Confirmation state is mirrored from the server so refreshes and multiple channels stay consistent.
  const [followups, setFollowups] = useState<string[]>([]);
  const [items, setItems] = useState<Message[]>([]),
    [q, setQ] = useState(""),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [code, setCode] = useState(""),
    [summary, setSummary] = useState<Summary | null>(null),
    [deadline, setDeadline] = useState<number | null>(null),
    [clock, setClock] = useState(0);
  const remaining = deadline === null ? 0 : Math.max(0, Math.ceil((deadline - clock) / 1000));
  const expired = !!summary && (!code || remaining === 0);
  const countdown = String(Math.floor(remaining / 60)).padStart(2, "0") + ":" + String(remaining % 60).padStart(2, "0");
  const end = useRef<HTMLDivElement>(null);
  async function load() {
    // Rehydrate the active conversation and convert its server deadline to a monotonic browser clock.
    const h = await api("chat/conversations");
    setItems(h.messages);
    setCode(h.confirm || "");
    setSummary(h.confirmation_summary || null);
    const current = performance.now();
    setClock(current);
    setDeadline(
      typeof h.confirmation_deadline === "number" && typeof h.server_time === "number"
        ? current + (h.confirmation_deadline - h.server_time) * 1000
        : null,
    );
  }
  useEffect(() => {
    load().catch((e) => setError(e.message));
  }, []);
  useEffect(() => {
    if (deadline === null) return;
    const tick = () => setClock(performance.now());
    tick();
    const timer = window.setInterval(tick, 250);
    window.addEventListener("focus", tick);
    document.addEventListener("visibilitychange", tick);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("focus", tick);
      document.removeEventListener("visibilitychange", tick);
    };
  }, [deadline]);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" });
  }, [items, busy]);
  async function send(question: string) {
    // Route resets separately and keep confirmation messages inside the server's expiry window.
    if (busy || !question.trim()) return;
    if (question.startsWith("/confirm ") && (deadline === null || performance.now() >= deadline)) {
      setClock(performance.now());
      return;
    }
    setBusy(true);
    setError("");
    setQ("");
    try {
      if (question === "/reset") {
        await api("chat/reset", {});
        setFollowups([]);
        onReset?.();
      } else {
        const result = await api("chat/messages", { question });
        setFollowups(result.choices || []);
      }
      await load();
      await refresh();
    } catch (e) {
      setError((e as Error).message);
      if (question.startsWith("/confirm ")) await load().catch(() => {});
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="card assistant">
      <div className="row border-b px-5 py-3">
        <span className="flex items-center gap-2">
          <Sparkles size={17} className="text-primary" />
          {config.engine} · Tuition tools
        </span>
        <Button
          size="sm"
          variant="outline"
          disabled={busy}
          onClick={() => send("/reset")}
        >
          <Plus size={16} />
          New chat
        </Button>
      </div>
      <div className="flex-1 p-5 overflow-y-auto">
        {previous}
        {!items.length && (
          <div className="intro">
            <img alt="Milo, the EduFlow assistant" className="mx-auto milo" src="/milo.webp" width="98" height="98" />
            <h2>How can I help with tuition?</h2>
            <p>
              Ask in English or Bahasa Melayu. Review the details before
              confirming a booking. Use /support to contact the team.
            </p>
            <div className="grid sm:grid-cols-2 gap-3 mt-7 text-left">
              {[
                staff
                  ? "List classes for year 5"
                  : "Saya nak daftar Adam, Darjah 5, Matematik dan English, pakej Basic.",
                "What is the refund policy?",
                "Senaraikan pakej dan yuran",
                "Check payment status",
                "/resume",
              ].map((s) => (
                <Button
                  key={s}
                  variant="outline"
                  className="h-auto min-h-14 whitespace-normal justify-start text-left p-4"
                  onClick={() => send(s)}
                >
                  {s}
                </Button>
              ))}
            </div>
          </div>
        )}
        {items.map((m) => (
          <div key={m.id} className="exchange">
            <div>{m.question}</div>
            <strong className="flex gap-2 items-center capitalize">
              <Sparkles size={16} />
              {m.mode}
            </strong>
            <p className="whitespace-pre-wrap">{m.answer}</p>
            {m.citations.map((c, j) => (
              <details key={j}>
                <summary>
                  <BookOpen size={14} className="inline mr-2" />[{j + 1}]{" "}
                  {c.title}
                </summary>
                <p>{c.text}</p>
              </details>
            ))}
            {m === items[items.length - 1] && !summary && followups.length > 0 && <div className="mt-3 flex flex-wrap gap-2">
              {followups.map(label => <Button key={label} size="sm" variant="outline" disabled={busy} onClick={() => send(label)}>{label}</Button>)}
            </div>}
            {m.reference && pending.includes(m.reference) && (
              <Button onClick={() => pay(m.reference!)}>
                Continue to payment <ArrowRight size={16} />
              </Button>
            )}
          </div>
        ))}
        {summary && (
          <div className="mx-auto max-w-[740px] rounded-xl border p-4 space-y-3">
            <h3 className="font-semibold">Booking confirmation</h3>
            <p className="font-medium">{summary.name} · Year {summary.year}</p>
            <div className="text-sm space-y-1">
              {summary.classes.map((c) => (
                <p key={c.id}>{c.name} · {days[c.day]} {c.start} · {c.tutor}</p>
              ))}
              <p>{summary.plan} · One month</p>
              <p className="font-semibold">Total: RM {summary.amount}</p>
            </div>
            {expired ? (
              <p role="status" className="text-sm text-red-600">
                Booking confirmation has expired.
              </p>
            ) : (
              <p className="flex items-center gap-2 text-sm text-amber-700">
                <Clock size={16} />
                Confirmation expires in <span role="timer">{countdown}</span>
              </p>
            )}
            <div className="flex flex-wrap gap-2">
              <Button disabled={busy || expired} onClick={() => send("/confirm " + code)}>
                Confirm booking
              </Button>
              {expired && (
                <Button disabled={busy} variant="outline" onClick={() => send("/review")}>
                  Review booking again
                </Button>
              )}
              <Button disabled={busy} variant="outline" onClick={() => send("/cancel")}>
                Cancel
              </Button>
            </div>
          </div>
        )}
        {error && <p role="alert">{error}</p>}
        {busy && <p className="animate-pulse text-primary">Working…</p>}
        <div ref={end} />
      </div>
      <form
        className="flex gap-2 m-4"
        onSubmit={(e) => {
          e.preventDefault();
          send(q);
        }}
      >
        <input
          aria-label="Message"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Ask EduFlow AI…"
          maxLength={1600}
        />
        <Button disabled={!q.trim() || busy} aria-label="Send">
          <Send size={17} />
        </Button>
      </form>
    </section>
  );
}
