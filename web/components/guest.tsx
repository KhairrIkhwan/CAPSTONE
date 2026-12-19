/** Public assistant UI with a separate, explicit parent-registration flow. */

import { useEffect, useRef, useState } from "react";
import { Send, Sparkles } from "lucide-react";
import { api, Config, User } from "@/lib/data";
import { Login } from "./account";
import { Button } from "./ui/button";

type Message = { question: string; answer: string; registration?: boolean; choices?: string[]; citations: {title: string; text: string}[] };

/** Render public consultation and pass the completed account to the portal shell. */
export default function Guest({config, complete, initialForm}: {
  config: Config; complete: (u: User) => void; initialForm?: "register" | "login";
}) {
  const [form, setForm] = useState<"register" | "login" | "">(initialForm || "");
  const [items, setItems] = useState<Message[]>([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [step, setStep] = useState<"" | "name" | "email" | "password" | "verify">("");
  const [details, setDetails] = useState({name: "", email: ""});

  const transcript = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const panel = transcript.current;
    if (panel) panel.scrollTop = panel.scrollHeight;
  }, [items, busy, error]);

  function beginRegistration() {
    // Start a local registration conversation without sending identity fields to guest chat.
    setForm("");
    setDetails({name: "", email: ""});
    setQuestion("");
    setError("");
    setStep("name");
    setItems(old => [...old, {question: "Register here", answer: "What is your full name?", citations: []}]);
  }

  function cancelRegistration() {
    // Discard unfinished registration input and return to consultation mode.
    setStep("");
    setDetails({name: "", email: ""});
    setQuestion("");
    setError("");
  }

  async function registerReply(q: string) {
    // Validate name, email, and password in order, then send credentials only to auth/register.
    if (step === "verify") return;
    if (q === "/register" && step !== "password") { beginRegistration(); return; }
    if (q === "/cancel" && step !== "password") {
      cancelRegistration();
      return;
    }
    if (step === "name" || step === "email") {
      const value = q.trim();
      if (step === "name" && (!value || value.length > 80)) {
        setError("Enter your full name (1–80 characters).");
        return;
      }
      if (step === "email" && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value)) {
        setError("Enter a valid email address.");
        return;
      }
      setDetails(old => ({...old, [step]: value}));
      setItems(old => [...old, {
        question: step === "name" ? "Name provided" : "Email provided",
        answer: step === "name" ? "What is your email address?" : "Create a password (8–128 characters). Your input is hidden and will not appear in this conversation.",
        citations: []
      }]);
      setQuestion("");
      setError("");
      setStep(step === "name" ? "email" : "password");
      return;
    }
    if (q.length < 8 || q.length > 128) {
      setError("Password must contain 8–128 characters.");
      setQuestion("");
      return;
    }
    setBusy(true);
    setQuestion("");
    setError("");
    try {
      // Credentials go directly to the authentication endpoint, not guest chat.
      const result = await api<User & {verify?: boolean}>("auth/register", {...details, password: q});
      setDetails({name: "", email: ""});
      if (result.verify) {
        setStep("verify");
        setItems(old => [...old, {question: "Password submitted", answer: "Check your email to verify your account. Return to this browser to continue.", citations: []}]);
      } else {
        sessionStorage.setItem("continue-chat", "1");
        complete(result);
      }
    } catch(e) {
      setError((e as Error).message);
    } finally { setBusy(false); }
  }
  async function send(q: string) {
    // Keep consultation messages on the guest endpoint and hand registration requests to the local form.
    if (!q.trim() || busy) return;
    if (step) { await registerReply(q); return; }
    if (q.trim().toLowerCase() === "/register") { beginRegistration(); return; }
    setBusy(true);
    setError("");
    try {
      const answer = await api("guest/chat", {question: q});
      setItems(old => [...old, {question: q, ...answer}]);
      setQuestion("");
      if (answer.registration && /\b(register|sign up|daftar|enrol)\b/i.test(q) && !/\b(password|kata laluan)\b/i.test(q)) {
        beginRegistration();
      }
    } catch(e) {
      setError((e as Error).message);
    } finally { setBusy(false); }
  }
  return (
    <main className="min-h-screen p-4 sm:p-10 max-w-6xl mx-auto">
      <header className="flex flex-wrap justify-between items-center gap-3 mb-8">
        <div><h1 className="text-3xl font-bold">EduFlow AI</h1><p>Discover tuition before you register.</p></div>
        <div className="flex gap-2">
          <Button disabled={busy} variant="outline" onClick={() => {cancelRegistration(); setForm("login");}}>Sign in</Button>
          <Button disabled={busy} onClick={() => {cancelRegistration(); setForm("register");}}>Register as a parent</Button>
        </div>
      </header>
      <div className={form ? "grid lg:grid-cols-[1fr_380px] gap-5" : ""}>
        <section className="card flex flex-col min-h-[560px]">
          <div className="row border-b px-5 py-4"><span className="flex items-center gap-2 font-semibold"><Sparkles size={20}/> Guest tuition assistant</span><span>Multilingual</span></div>
          <div ref={transcript} className="p-5 flex-1 overflow-auto max-h-[60vh]" aria-live="polite">
            {!items.length && <>
              <h2 className="text-xl font-semibold">Hi! I’m EduFlow’s AI tuition assistant.</h2>
              <p className="my-3">What would you like to explore about our classes, fees or tuition policies? No account required. Please do not share passwords or personal student details.</p>
              <div className="grid sm:grid-cols-2 gap-2">
                {["Show monthly plans and fees", "List classes for Year 5", "What is the refund policy?", "Recommend a plan for Mathematics and English"].map(q => <Button key={q} variant="outline" className="h-auto whitespace-normal" disabled={busy} onClick={() => send(q)}>{q}</Button>)}
              </div>
            </>}
            {items.map((item,i) => <div key={i} className="exchange">
              <div>{item.question}</div><p className="whitespace-pre-wrap">{item.answer}</p>
              {item.citations.map((c,j) => <details key={j}><summary className="cursor-pointer">[{j + 1}] {c.title}</summary><p>{c.text}</p></details>)}
              {i === items.length - 1 && !step && !!item.choices?.length && <div className="flex flex-wrap gap-2 mt-3">
                {item.choices.map(label => <Button key={label} size="sm" variant="outline" disabled={busy} onClick={() => send(label)}>{label}</Button>)}
              </div>}
              {item.registration && !step && <div className="flex flex-wrap gap-2 mt-2">
                <Button onClick={beginRegistration}>Register here</Button>
                <Button variant="outline" onClick={() => {cancelRegistration(); setForm("login");}}>I already have an account</Button>
                <a className="link" href="/?auth=register">Register on website</a>
                <a className="link" href="/?auth=login">Open website login</a>
              </div>}
            </div>)}
            {busy && <p>Working…</p>}{error && <p role="alert">{error}</p>}
          </div>
          <form className="flex gap-2 p-4 border-t" onSubmit={e => {e.preventDefault(); send(question);}}>
            <input
              key={step}
              aria-label={step === "name" ? "Full name" : step === "email" ? "Email" : step === "password" ? "Password" : "Guest message"}
              type={step === "password" ? "password" : step === "email" ? "email" : "text"}
              autoComplete={step === "password" ? "new-password" : step === "name" ? "name" : step === "email" ? "email" : "off"}
              placeholder={step === "name" ? "Enter your full name" : step === "email" ? "Enter your email" : step === "password" ? "Create a password" : "Ask about tuition"}
              value={question}
              onChange={e => setQuestion(e.target.value)}
              maxLength={step === "password" ? 128 : step === "name" ? 80 : 1600}
              disabled={busy || step === "verify"}
            />
            <Button aria-label="Send guest message" disabled={busy || !question.trim() || step === "verify"}><Send size={17}/></Button>
          </form>
          <div className="flex flex-wrap gap-2 p-4 pt-0">{step ? <Button variant="outline" disabled={busy} onClick={cancelRegistration}>Cancel registration</Button> : <Button variant="outline" disabled={busy} onClick={beginRegistration}>Ready to register?</Button>}
          {step && <a className="link" href="/?auth=register">Register on website instead</a>}
          {config.telegramUsername && <Button variant="outline" asChild><a href={"https://t.me/" + config.telegramUsername}>Chat on Telegram</a></Button>}</div>
        </section>
        {form && <section><Login key={form} config={config} complete={(u) => { if (items.length) sessionStorage.setItem("continue-chat", "1"); complete(u); }} embedded initialRegister={form === "register"}/><Button variant="outline" onClick={() => setForm("")}>Back to guest consultation</Button></section>}
      </div>
      {config.demo && !form && !step && <Button className="mt-5" variant="outline" onClick={() => api<User>("auth/demo", {}).then(complete).catch(e=>setError(e.message))}>Open demo workspace</Button>}
    </main>
  );
}
