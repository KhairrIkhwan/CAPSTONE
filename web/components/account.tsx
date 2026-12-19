/** Account controls for the portal brand, parent registration, and sign-in. */

import { FormEvent, useState } from "react";
import { GraduationCap } from "lucide-react";
import { Button } from "./ui/button";
import { api, Config, User } from "@/lib/data";
/** Shared EduFlow wordmark used in account and portal entry points. */
export function Brand() {
  return (
    <div className="brand">
      <span>
        <GraduationCap size={26} strokeWidth={2.2} />
      </span>
      EduFlow<b>AI</b>
    </div>
  );
}
export function Login({
  config,
  complete,
  embedded = false,
  initialRegister = false,
}: {
  config: Config;
  complete: (u: User) => void;
  embedded?: boolean;
  initialRegister?: boolean;
}) {
  // Reuse one form for registration and login while keeping submission feedback local to the form.
  const [register, setRegister] = useState(initialRegister),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function login(e: FormEvent<HTMLFormElement>) {
    // Send only the fields rendered for the selected authentication mode.
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const result = await api(
        register ? "auth/register" : "auth/login",
        Object.fromEntries(new FormData(e.currentTarget)),
      );
      if (result.verify) setError("Check your email for a verification link. Return to this browser to continue.");
      else complete(result);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className={embedded ? "" : "min-h-screen grid place-items-center p-4"}>
      <section className="card p-8 w-full max-w-[420px]">
        <Brand />
        <h1 className="mt-8 mb-5">
          {register ? "Create parent account" : "Sign in"}
        </h1>
        <form onSubmit={login} className="stack">
          {register && (
            <label>
              Full name
              <input name="name" required maxLength={80} />
            </label>
          )}
          <label>
            Email
            <input name="email" type="email" required />
          </label>
          <label>
            Password
            <input
              name="password"
              type="password"
              maxLength={128}
              autoComplete={register ? "new-password" : "current-password"}
              minLength={8}
              required
              placeholder="At least 8 characters"
            />
          </label>
          {error && <p role="alert">{error}</p>}
          <Button disabled={busy}>
            {register ? "Create account" : "Sign in"}
          </Button>
          {config.oidc && (
            <Button asChild variant="outline">
              <a href="/api/auth/oidc">Single sign-on</a>
            </Button>
          )}
          <button
            type="button"
            className="link"
            onClick={() => {
              setRegister(!register);
              setError("");
            }}
          >
            {register ? "Already registered? Sign in" : "Register as a parent"}
          </button>
          {config.demo && (
            <Button
              type="button"
              variant="outline"
              onClick={() =>
                api<User>("auth/demo", {})
                  .then(complete)
                  .catch((e) => setError(e.message))
              }
            >
              Open demo workspace
            </Button>
          )}
        </form>
      </section>
    </div>
  );
}
