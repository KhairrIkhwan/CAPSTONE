import { useState, useEffect, useRef } from "react";
import { Sparkles, Plus, BookOpen, Send, ArrowRight } from "lucide-react";
import { api, Config } from "@/lib/data";
import { Button } from "./ui/button";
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
}: {
  staff: boolean;
  config: Config;
  refresh: () => Promise<void>;
  pay: (s: string) => void;
  pending: string[];
}) {
  const [items, setItems] = useState<Message[]>([]),
    [q, setQ] = useState(""),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [code, setCode] = useState("");
  const end = useRef<HTMLDivElement>(null);
  async function load() {
    const h = await api("chat/conversations");
    setItems(h.messages);
    setCode(h.confirm || "");
  }
  useEffect(() => {
    load().catch((e) => setError(e.message));
  }, []);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" });
  }, [items, busy]);
  async function send(question: string) {
    if (busy || !question.trim()) return;
    setBusy(true);
    setError("");
    setQ("");
    try {
      if (question === "/reset") await api("chat/reset", {});
      else await api("chat/messages", { question });
      await load();
      await refresh();
    } catch (e) {
      setError((e as Error).message);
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
        {!items.length && (
          <div className="intro">
            <Sparkles className="text-primary mx-auto" size={38} />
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
            {m.reference && pending.includes(m.reference) && (
              <Button onClick={() => pay(m.reference!)}>
                Continue to payment <ArrowRight size={16} />
              </Button>
            )}
          </div>
        ))}
        {code && (
          <div className="flex gap-2 mx-auto max-w-[740px]">
            <Button disabled={busy} onClick={() => send("/confirm " + code)}>
              Confirm booking
            </Button>
            <Button
              disabled={busy}
              variant="outline"
              onClick={() => send("/cancel")}
            >
              Cancel
            </Button>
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
