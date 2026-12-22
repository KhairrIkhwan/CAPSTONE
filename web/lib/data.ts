/** Shared browser types, formatting helpers, API transport, and timetable logic. */

export type User = {
  id: string;
  name: string;
  email: string;
  role: "parent" | "admin" | "super_admin";
  telegram: boolean;
  enabled: boolean;
  verified: boolean;
};
export type Config = {
  demo: boolean;
  mail: string;
  oidc: boolean;
  engine: string;
  stripe: boolean;
  telegram: boolean;
  telegramUsername?: string;
};
export const money = (val: number) => "RM " + val.toLocaleString("en-US");
export const date = (d: string) =>
  new Date(d).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "Asia/Kuala_Lumpur",
  });
export function initials(name: string) {
  return name
    .split(" ")
    .filter(Boolean)
    .map((p) => p[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();
}
export async function api<T = any>(
  path: string,
  body?: unknown,
  method = body === undefined ? "GET" : "POST",
  retry = true,
): Promise<T> {
  // FormData supplies its own content type boundary, while JSON requests use the API's expected format.
  const multipart = body instanceof FormData;
  const res = await fetch("/api/v1/" + path, {
    method,
    headers: {
      "X-EduFlow": "1",
      ...(multipart ? {} : { "Content-Type": "application/json" }),
    },
    body: multipart ? body : JSON.stringify(body),
    cache: "no-store",
  });
  if (
    res.status === 401 &&
    retry &&
    (!path.startsWith("auth/") || path === "auth/me")
  ) {
    // Share one refresh request when several API calls fail at the same time.
    refreshing ??= api("auth/refresh", {}, "POST", false).finally(() => {
      refreshing = null;
    });
    await refreshing;
    return api<T>(path, body, method, false);
  }
  const result = await res.json().catch(() => null);
  if (!res.ok) {
    // Convert both field-validation errors and ordinary API errors for the UI.
    const problem = result?.detail;
    throw new Error(
      Array.isArray(problem)
        ? problem.map((p) => p.loc.at(-1) + ": " + p.msg).join(". ")
        : problem || "Service temporarily unavailable. Please retry.",
    );
  }
  return result;
}
let refreshing: Promise<unknown> | null = null;
export type Child = { id: string; name: string; year: number; owner: string };
export type Subject = {
  id: string;
  name: string;
  malay: string;
  active: boolean;
};
export type Plan = {
  id: string;
  name: string;
  limit: number;
  price: number;
  subjects: string[];
  active: boolean;
};
export type Slot = {
  id: string;
  year: number;
  subject: string;
  tutor: string;
  day: number;
  start: string;
  capacity: number;
  available: number;
  active: boolean;
};
export type Summary = {
  name: string;
  year: number;
  amount: number;
  plan: string;
  quote: string;
  plan_id?: string;
  classes: {
    id: string;
    name: string;
    tutor: string;
    day: number;
    start: string;
  }[];
};
export type Enrolment = {
  id: string;
  renewal_of?: string;
  term_start?: string;
  student: string;
  owner: string;
  reference: string;
  amount: number;
  status: string;
  expires: string;
  confirmed: string | null;
  created_at: string;
  snapshot: Summary;
};
export type Data = {
  users: User[];
  classes: Slot[];
  subjects: Subject[];
  students: Child[];
  plans: Plan[];
  enrolments: Enrolment[];
  payments: {
    id: string;
    enrolment: string;
    amount: number;
    status: string;
    paid_at?: string;
    channel: string;
  }[];
  renewals: {
    reference: string;
    end: string;
    test: boolean;
    decision: "continue" | "stop" | null;
    due?: string;
    notified?: string | null;
    email_status?: string;
  }[];
  notifications: {
    id: string;
    message: string;
    read: boolean;
    reference?: string;
    created_at: string;
  }[];
  tickets: { owner: string; id: string; question: string; reply?: string }[];
  outbox: {
    id: string;
    owner: string;
    created_at: string;
    email_status: string;
    reference?: string;
  }[];
  events: {
    id: string;
    description: string;
    reference?: string;
    created_at: string;
    actor: string;
  }[];
};
export type Article = {
  id: string;
  title: string;
  body: string;
  created_at: string;
};
export const days = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];
export const label = (state: string) =>
  state[0] + state.slice(1).toLowerCase().replaceAll("_", " ");
export function schedule(records: Enrolment[], time = Date.now()) {
  // Shift UTC into Malaysia time before comparing the weekday and local class time.
  const local = new Date(time + 8 * 3600_000),
    today = (local.getUTCDay() + 6) % 7;
  return records
    .filter((e) => e.status === "CONFIRMED")
    .flatMap((e) =>
      e.snapshot.classes.map((c) => {
        let offset = (7 + c.day - today) % 7;
        if (!offset && c.start < local.toISOString().slice(11, 16)) offset = 7;
        return { ...c, offset, child: e.snapshot.name, e };
      }),
    )
    .sort((a, b) => a.offset - b.offset || a.start.localeCompare(b.start));
}
export const roles = {
  parent: "Parent",
  admin: "Admin",
  super_admin: "Super admin",
};
export type Run = (
  job: () => Promise<unknown>,
  message?: string,
) => Promise<void>;
