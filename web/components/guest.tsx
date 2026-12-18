import { useState } from "react";
import { Send, Sparkles } from "lucide-react";
import { api, Config, User } from "@/lib/data";
import { Login } from "./account";
import { Button } from "./ui/button";

type Message = { question: string; answer: string; registration?: boolean; citations: {title: string; text: string}[] };

export default function Guest({config, complete, initialForm}: {
  config: Config; complete: (u: User) => void; initialForm?: "register" | "login";
}) {
  const [form, setForm] = useState<"register" | "login" | "">(initialForm || "");
  const [items, setItems] = useState<Message[]>([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function send(q: string) {
    if (!q.trim() || busy) return;
    setBusy(true);
    setError("");
    try {
      const answer = await api("guest/chat", {question: q});
      setItems(old => [...old, {question: q, ...answer}]);
      setQuestion("");
    } catch(e) {
      setError((e as Error).message);
    } finally { setBusy(false); }
  }
  return (
    <main className="min-h-screen p-4 sm:p-10 max-w-6xl mx-auto">
      <header className="flex flex-wrap justify-between items-center gap-3 mb-8">
        <div><h1 className="text-3xl font-bold">EduFlow AI</h1><p>Discover tuition before you register.</p></div>
        <div className="flex gap-2">
          <Button variant="outline" onClick={() => setForm("login")}>Sign in</Button>
          <Button onClick={() => setForm("register")}>Register as a parent</Button>
        </div>
      </header>
      <div className={form ? "grid lg:grid-cols-[1fr_380px] gap-5" : ""}>
        <section className="card flex flex-col min-h-[560px]">
          <div className="row border-b px-5 py-4"><span className="flex items-center gap-2 font-semibold"><Sparkles size={20}/> Guest tuition assistant</span><span>English / Bahasa Melayu</span></div>
          <div className="p-5 flex-1 overflow-auto max-h-[60vh]" aria-live="polite">
            {!items.length && <>
              <h2 className="text-xl font-semibold">How can I help you today?</h2>
              <p className="my-3">Ask about prices, subjects, schedules and policies. No account required. Please do not share passwords or personal student details.</p>
              <div className="grid sm:grid-cols-2 gap-2">
                {["Show monthly plans and fees", "List classes for Year 5", "What is the refund policy?", "Recommend a plan for Mathematics and English"].map(q => <Button key={q} variant="outline" className="h-auto whitespace-normal" disabled={busy} onClick={() => send(q)}>{q}</Button>)}
              </div>
            </>}
            {items.map((item,i) => <div key={i} className="exchange">
              <div>{item.question}</div><p className="whitespace-pre-wrap">{item.answer}</p>
              {item.citations.map((c,j) => <details key={j}><summary>{c.title}</summary><p>{c.text}</p></details>)}
              {item.registration && <div className="flex flex-wrap gap-2 mt-2">
                <Button onClick={() => setForm("register")}>Register here</Button>
                <Button variant="outline" onClick={() => setForm("login")}>I already have an account</Button>
                <a className="link" href="/?auth=register">Register on website</a>
                <a className="link" href="/?auth=login">Open website login</a>
              </div>}
            </div>)}
            {busy && <p>Working…</p>}{error && <p role="alert">{error}</p>}
          </div>
          <form className="flex gap-2 p-4 border-t" onSubmit={e => {e.preventDefault(); send(question);}}>
            <input aria-label="Guest message" placeholder="Ask about tuition" value={question} onChange={e => setQuestion(e.target.value)} maxLength={1600}/>
            <Button aria-label="Send guest message" disabled={busy || !question.trim()}><Send size={17}/></Button>
          </form>
          <div className="flex flex-wrap gap-2 p-4 pt-0"><Button variant="outline" disabled={busy} onClick={() => send("/register")}>Ready to register?</Button>
          {config.telegramUsername && <Button variant="outline" asChild><a href={"https://t.me/" + config.telegramUsername}>Chat on Telegram</a></Button>}</div>
        </section>
        {form && <section><Login key={form} config={config} complete={(u) => { if (items.length) sessionStorage.setItem("continue-chat", "1"); complete(u); }} embedded initialRegister={form === "register"}/><Button variant="outline" onClick={() => setForm("")}>Back to guest consultation</Button></section>}
      </div>
      {config.demo && !form && <Button className="mt-5" variant="outline" onClick={() => api<User>("auth/demo", {}).then(complete).catch(e=>setError(e.message))}>Open demo workspace</Button>}
    </main>
  );
}
