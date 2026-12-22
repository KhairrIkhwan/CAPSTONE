/** Public assistant UI with a separate, explicit parent-registration flow. */

import { useEffect, useRef, useState } from "react";
import {
  Send,
  Sparkles,
  CalendarDays,
  Wallet,
  BookOpen,
  ArrowUpRight,
  Languages,
} from "lucide-react";
import { api, Config, User } from "@/lib/data";
import ParentChat from "./parent-chat";
import { Milo } from "./milo";
import { Brand, Login } from "./account";
import { Button } from "./ui/button";

type Message = {
  question: string;
  answer: string;
  registration?: boolean;
  choices?: string[];
  citations: { title: string; text: string }[];
};

/** Render public consultation and keep the consultation on screen when a parent joins in chat. */
export default function Guest({
  config,
  openPortal,
  initialForm,
}: {
  config: Config;
  openPortal: (u: User) => void;
  initialForm?: "register" | "login";
}) {
  const [form, setForm] = useState<"register" | "login" | "">(
    initialForm || "",
  );
  const [items, setItems] = useState<Message[]>([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [step, setStep] = useState<
    "" | "name" | "email" | "password" | "repeat" | "review" | "verify"
  >("");
  const [details, setDetails] = useState({ name: "", email: "" });

  const password = useRef("");
  const [parent, setParent] = useState<User>();
  const [chatLogin, setChatLogin] = useState(false);
  const [needsClaim, setNeedsClaim] = useState(false);
  const masked = step === "password" || step === "repeat";

  async function enterChat(u: User) {
    if (u.role !== "parent") {
      openPortal(u);
      return;
    }
    password.current = "";
    setDetails({ name: "", email: "" });
    setQuestion("");
    setStep("");
    setForm("");
    localStorage.removeItem("signed-out");
    sessionStorage.setItem("chat-parent-id", u.id);
    setError("");
    try {
      await api("guest/claim", {});
      setNeedsClaim(false);
    } catch {
      setNeedsClaim(true);
    }
    setParent(u);
  }

  useEffect(() => {
    if (location.pathname !== "/chat") return;
    if (location.hash.startsWith("#verify=")) {
      const code = location.hash.slice(8);
      history.replaceState(null, "", location.pathname);
      api<User>("auth/verify", { code })
        .then(enterChat)
        .catch((e) => setError(e.message));
    } else {
      const id = sessionStorage.getItem("chat-parent-id");
      if (id)
        api<User>("auth/me")
          .then((u) => {
            if (u.id === id && u.role === "parent") enterChat(u);
          })
          .catch(() => sessionStorage.removeItem("chat-parent-id"));
    }
  }, []);

  function exchange(question: string, answer: string, registration = false) {
    setItems((old) => [
      ...old,
      { question, answer, registration, citations: [] },
    ]);
  }
  function chooseMethod() {
    cancelRegistration();
    setForm("");
    exchange("Register", "How would you like to continue?", true);
  }

  const transcript = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const panel = transcript.current;
    if (panel) panel.scrollTop = panel.scrollHeight;
  }, [items, busy, error]);

  function beginRegistration() {
    // Start a local registration conversation without sending identity fields to guest chat.
    setForm("");
    setDetails({ name: "", email: "" });
    setQuestion("");
    setError("");
    password.current = "";
    setStep("name");
    setItems((old) => [
      ...old,
      {
        question: "Register here",
        answer: "What is your full name?",
        citations: [],
      },
    ]);
  }

  function editRegistration() {
    password.current = "";
    setError("");
    setQuestion(details.name);
    setStep("name");
    exchange(
      "Edit registration",
      "Update your full name, then review your email and enter your password again.",
    );
  }

  function cancelRegistration() {
    // Discard unfinished registration input and return to consultation mode.
    password.current = "";
    setStep("");
    setDetails({ name: "", email: "" });
    setQuestion("");
    setError("");
  }

  async function registerReply(q: string) {
    // Validate name, email, and password in order, then send credentials only to auth/register.
    if (step === "verify" || step === "review") return;
    if (!masked && q === "/cancel") {
      cancelRegistration();
      return;
    }
    const value = q.trim();
    setError("");
    if (step === "name" || step === "email") {
      if (step === "name" && (!value || value.length > 80)) {
        setError("Enter your full name (1–80 characters).");
        return;
      }
      if (step === "email" && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value)) {
        setError("Enter a valid email address.");
        return;
      }
      setDetails((old) => ({ ...old, [step]: value }));
      exchange(
        value,
        step === "name"
          ? "What is your email address?"
          : "Create a password (8–128 characters).",
      );
      setStep(step === "name" ? "email" : "password");
    } else if (step === "password") {
      if (q.length < 8 || q.length > 128) {
        setQuestion("");
        setError("Use 8–128 characters for your password.");
        return;
      }
      password.current = q;
      exchange("Password entered", "Please enter the same password again.");
      setStep("repeat");
    } else if (step === "repeat") {
      if (q !== password.current) {
        password.current = "";
        setError("Passwords didn’t match. Please enter a new password.");
        setStep("password");
      } else {
        exchange(
          "Password confirmed",
          "Review your details before creating your parent account.",
        );
        setStep("review");
      }
    }
    setQuestion(step === "name" ? details.email : "");
  }

  async function createAccount() {
    if (step !== "review" || busy || !password.current) return;
    setBusy(true);
    setError("");
    try {
      const request = api<User & { verify?: boolean }>(
        "auth/register?chat=true",
        { ...details, password: password.current },
      );
      password.current = "";
      const u = await request;
      if (u.verify) {
        setStep("verify");
        exchange(
          "Registration submitted",
          "Paste the verification link from your email below, or open it in another tab and return here.",
        );
      } else {
        exchange(
          "Create my account",
          "Your parent account is ready. Choose /resume to continue your tuition selection here.",
        );
        await enterChat(u);
      }
    } catch (e) {
      cancelRegistration();
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function send(q: string) {
    // Keep consultation messages on the guest endpoint and hand registration requests to the local form.
    if (!q.trim() || busy) return;
    if (step) {
      await registerReply(q);
      return;
    }
    const choice = q.trim().toLowerCase();
    if (choice === "/register") {
      chooseMethod();
      return;
    }
    if (items.at(-1)?.registration) {
      if (choice === "register here in chat") {
        beginRegistration();
        return;
      }
      if (choice === "register on website") {
        location.assign("/?auth=register");
        return;
      }
      if (choice === "i already have an account") {
        cancelRegistration();
        setChatLogin(true);
        setForm("login");
        return;
      }
      if (choice === "continue browsing") {
        setQuestion("");
        exchange(q, "Of course! Which classes interest you?");
        return;
      }
    }
    setBusy(true);
    setError("");
    try {
      const answer = await api("guest/chat", { question: q });
      setItems((old) => [...old, { question: q, ...answer }]);
      setQuestion("");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  if (parent)
    return (
      <>
        {needsClaim && (
          <Button onClick={() => enterChat(parent)}>
            Retry transferring my tuition choices
          </Button>
        )}
        <ParentChat
          user={parent}
          config={config}
          onReset={() => setItems([])}
          previous={items.map((item, i) => (
            <div key={i} className="exchange">
              <div>{item.question}</div>
              <p className="whitespace-pre-wrap">{item.answer}</p>
              {item.citations.map((c, j) => (
                <details key={j}>
                  <summary>
                    [{j + 1}] {c.title}
                  </summary>
                  <p>{c.text}</p>
                </details>
              ))}
            </div>
          ))}
          onLogout={() => {
            sessionStorage.removeItem("chat-parent-id");
            setParent(undefined);
            setItems([]);
            cancelRegistration();
            setChatLogin(false);
            setNeedsClaim(false);
          }}
        />
      </>
    );
  return (
    <main className="public-page">
      <header className="flex flex-wrap justify-between items-center gap-3 mb-8">
        <Brand />
        <div className="flex gap-2">
          <Button
            disabled={busy}
            variant="outline"
            onClick={() => {
              cancelRegistration();
              setChatLogin(false);
              setForm("login");
            }}
          >
            Sign in
          </Button>
          <Button
            disabled={busy}
            onClick={() => {
              cancelRegistration();
              setChatLogin(false);
              setForm("register");
            }}
          >
            Register as a parent
          </Button>
        </div>
      </header>
      <div className={"public-layout " + (form ? "with-login" : "")}>
        {!form && (
          <section className="public-intro">
            <div className="eyebrow">
              <span /> Online tuition · Years 1–6
            </div>
            <h1>
              Find the right <br />
              <strong>tuition plan.</strong>
            </h1>
            <p>
              Compare monthly fees, explore subjects and find a class time that
              fits your family.
            </p>
            <Milo />
            {config.demo && !step && (
              <Button
                variant="outline"
                className="demo-access"
                onClick={() =>
                  api<User>("auth/demo", {})
                    .then(openPortal)
                    .catch((e) => setError(e.message))
                }
              >
                Open demo workspace <ArrowUpRight size={16} />
              </Button>
            )}
          </section>
        )}
        <section className="guest-chat card flex flex-col">
          <div className="row guest-bar">
            <div className="flex gap-3 items-center">
              <img src="/milo.webp" alt="" width="42" height="42" />
              <div>
                <b>Milo</b>
                <em>Guest tuition assistant</em>
              </div>
            </div>
            <span className="flex gap-2 items-center">
              <Languages size={17} />
              Multilingual
            </span>
          </div>
          <div
            ref={transcript}
            className="p-5 flex-1 overflow-auto max-h-[60vh]"
            aria-live="polite"
          >
            {!items.length && (
              <>
                <h2>
                  Hi, I’m Milo! <span aria-hidden="true">👋</span>
                </h2>
                <p className="mt-2 mb-5">
                  Ask me about classes in English or Bahasa Melayu. You can
                  start with a question below.
                </p>
                <div className="quick-questions">
                  {[
                    "Show monthly plans and fees",
                    "List classes for Year 5",
                    "What is the refund policy?",
                    "Recommend a plan for Mathematics and English",
                  ].map((q, i) => {
                    const Icon = [Wallet, CalendarDays, BookOpen, Sparkles][i];
                    return (
                      <Button
                        key={q}
                        variant="outline"
                        disabled={busy}
                        onClick={() => send(q)}
                      >
                        <Icon size={18} />
                        {q}
                        <ArrowUpRight size={16} />
                      </Button>
                    );
                  })}
                </div>
              </>
            )}
            {items.map((item, i) => (
              <div key={i} className="exchange">
                <div>{item.question}</div>
                <p className="whitespace-pre-wrap">{item.answer}</p>
                {item.citations.map((c, j) => (
                  <details key={j}>
                    <summary className="cursor-pointer">
                      [{j + 1}] {c.title}
                    </summary>
                    <p>{c.text}</p>
                  </details>
                ))}
                {i === items.length - 1 && !step && !!item.choices?.length && (
                  <div className="flex flex-wrap gap-2 mt-3">
                    {item.choices.map((label) => (
                      <Button
                        key={label}
                        size="sm"
                        variant="outline"
                        disabled={busy}
                        onClick={() => send(label)}
                      >
                        {label}
                      </Button>
                    ))}
                  </div>
                )}
                {item.registration &&
                  i === items.length - 1 &&
                  !step &&
                  !form && (
                    <div className="flex flex-wrap gap-2 mt-2">
                      <Button onClick={beginRegistration}>
                        Register here in chat
                      </Button>
                      <Button variant="outline" asChild>
                        <a href="/?auth=register">Register on website</a>
                      </Button>
                      <Button
                        variant="outline"
                        onClick={() => {
                          cancelRegistration();
                          setChatLogin(true);
                          setForm("login");
                        }}
                      >
                        I already have an account
                      </Button>
                      <Button
                        variant="outline"
                        onClick={() =>
                          exchange(
                            "Continue browsing",
                            "Of course! What would you like to explore?",
                          )
                        }
                      >
                        Continue browsing
                      </Button>
                    </div>
                  )}
              </div>
            ))}
            {busy && <p>Working…</p>}
            {error && <p role="alert">{error}</p>}
          </div>
          {step === "review" && (
            <section className="stack p-4" aria-label="Registration summary">
              <p>
                {details.name} · {details.email}
              </p>
              <p>Password confirmed</p>
              <div className="flex flex-wrap gap-2">
                <Button disabled={busy} onClick={createAccount}>
                  Confirm account creation
                </Button>
                <Button
                  variant="outline"
                  disabled={busy}
                  onClick={editRegistration}
                >
                  Edit details
                </Button>
              </div>
            </section>
          )}
          {step === "verify" && (
            <form
              className="stack p-4"
              onSubmit={async (e) => {
                e.preventDefault();
                if (busy) return;
                const code = question.trim().split("#verify=").pop();
                setQuestion("");
                setBusy(true);
                try {
                  const u = code
                    ? await api<User>("auth/verify", { code })
                    : await api<User>("auth/me");
                  if (u.email.toLowerCase() !== details.email.toLowerCase())
                    throw new Error();
                  await enterChat(u);
                } catch {
                  setError(
                    "Check the link for this account, or verify in this browser and try again.",
                  );
                } finally {
                  setBusy(false);
                }
              }}
            >
              <label>
                Email verification link
                <input
                  aria-label="Email verification link"
                  type="password"
                  autoComplete="off"
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  placeholder="Paste link, or leave blank if already verified"
                />
              </label>
              <Button disabled={busy}>Continue after verification</Button>
            </form>
          )}
          {step !== "verify" && step !== "review" && (
            <form
              className="guest-compose flex gap-2 p-4"
              onSubmit={(e) => {
                e.preventDefault();
                send(question);
              }}
            >
              <input
                key={step}
                aria-label={
                  step === "name"
                    ? "Full name"
                    : step === "email"
                      ? "Email"
                      : step === "repeat"
                        ? "Confirm password"
                        : step === "password"
                          ? "Password"
                          : "Guest message"
                }
                type={masked ? "password" : step === "email" ? "email" : "text"}
                autoComplete={
                  masked
                    ? "new-password"
                    : step === "name"
                      ? "name"
                      : step === "email"
                        ? "email"
                        : "off"
                }
                placeholder={
                  step === "name"
                    ? "Enter your full name"
                    : step === "email"
                      ? "Enter your email"
                      : step === "repeat"
                        ? "Repeat your password"
                        : step === "password"
                          ? "Create a password"
                          : "Ask about tuition"
                }
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                maxLength={masked ? 128 : step === "name" ? 80 : 1600}
                disabled={busy}
              />
              <Button
                aria-label="Send guest message"
                disabled={busy || !question.trim()}
              >
                <Send size={17} />
              </Button>
            </form>
          )}
          {!step && (
            <em className="text-center mx-4 mb-4">
              Keep passwords and student details out of public chat.
            </em>
          )}
          <div className="flex flex-wrap gap-2 px-5 pb-5 justify-center">
            {step ? (
              <Button
                variant="outline"
                disabled={busy}
                onClick={cancelRegistration}
              >
                Cancel registration
              </Button>
            ) : (
              <Button variant="outline" disabled={busy} onClick={chooseMethod}>
                Ready to register?
              </Button>
            )}
            {step && (
              <a className="link" href="/?auth=register">
                Register on website instead
              </a>
            )}
            {config.telegramUsername && (
              <Button variant="outline" asChild>
                <a href={"https://t.me/" + config.telegramUsername}>
                  Chat on Telegram
                </a>
              </Button>
            )}
          </div>
        </section>
        {form && (
          <section>
            <Login
              key={form}
              config={config}
              complete={chatLogin ? enterChat : openPortal}
              embedded
              initialRegister={form === "register"}
            />
            <Button variant="outline" onClick={() => setForm("")}>
              Back to guest consultation
            </Button>
          </section>
        )}
      </div>
    </main>
  );
}
