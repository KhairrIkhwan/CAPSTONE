/** Family and staff views for browsing tuition classes, plans, and students. */

import { useState } from "react";
import { Data, Slot, days, money, Child } from "@/lib/data";
import { Button } from "./ui/button";
import { Avatar, SubjectIcon } from "./dashboard";
import { Entry, years } from "./forms";
import { Plus } from "lucide-react";
/** Browse available classes, plans, or subjects, with staff edit actions when permitted. */
export function Catalogue({
  data,
  admin,
  edit,
  enrol,
}: {
  data: Data;
  admin: boolean;
  edit: (k: string, item?: Entry) => void;
  enrol: (c?: Slot) => void;
}) {
  const [tab, setTab] = useState("Classes"),
    [year, setYear] = useState(data.students[0]?.year || 5),
    [subject, setSubject] = useState("");
  return (
    <>
      <div className="row flex-wrap">
        <div className="flex gap-1 rounded-xl border bg-white p-1">
          {["Classes", "Plans", "Subjects"].map((t) => (
            <Button
              key={t}
              size="sm"
              variant={t === tab ? "soft" : "ghost"}
              onClick={() => setTab(t)}
            >
              {t}
            </Button>
          ))}
        </div>
        {admin && (
          <Button onClick={() => edit(tab)}>
            <Plus size={16} />
            Add{" "}
            {tab === "Classes"
              ? "class"
              : tab === "Subjects"
                ? "subject"
                : "plan"}
          </Button>
        )}
      </div>
      {tab === "Classes" && (
        <div className="flex gap-3">
          <select
            aria-label="Year"
            className="max-w-32"
            value={year}
            onChange={(e) => setYear(Number(e.target.value))}
          >
            {years.map((x) => (
              <option key={x} value={x}>
                Year {x}
              </option>
            ))}
          </select>
          <select
            aria-label="Subject"
            className="max-w-52"
            value={subject}
            onChange={(e) => setSubject(e.target.value)}
          >
            <option value="">All subjects</option>
            {data.subjects.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
        </div>
      )}
      <div className="cards">
        {tab === "Classes" &&
          data.classes
            .filter(
              (c) => c.year === year && (!subject || c.subject === subject),
            )
            .map((c) => (
              <section key={c.id} className="card stack p-5">
                <div className="row">
                  <SubjectIcon
                    name={
                      data.subjects.find((s) => s.id === c.subject)?.name || ""
                    }
                  />
                  <span className="tag">
                    {c.active ? c.available + " seats left" : "Hidden"}
                  </span>
                </div>
                <div>
                  <h2>
                    {data.subjects.find((s) => s.id === c.subject)?.name} · Year{" "}
                    {year}
                  </h2>
                  <p className="mt-1">
                    {days[c.day]} · {c.start} MYT
                  </p>
                  <p>{c.tutor} · 60 min</p>
                </div>
                <Button
                  disabled={!admin && !c.available}
                  variant={admin ? "outline" : "soft"}
                  onClick={() => (admin ? edit(tab, c) : enrol(c))}
                >
                  {admin ? "Edit class" : "Select class"}
                </Button>
              </section>
            ))}
        {tab === "Plans" &&
          data.plans.map((p) => (
            <section className="card stack p-6" key={p.id}>
              <h2>
                {p.name}
                {!p.active && " (hidden)"}
              </h2>
              <strong className="text-3xl">
                {money(p.price)}{" "}
                <small className="text-muted text-sm">/ month</small>
              </strong>
              <b>Up to {p.limit} subjects</b>
              <p className="grow">
                {data.subjects
                  .filter((s) => p.subjects.includes(s.id))
                  .map((s) => s.name)
                  .join(", ")}
              </p>
              {admin && (
                <Button variant="outline" onClick={() => edit(tab, p)}>
                  Edit plan
                </Button>
              )}
            </section>
          ))}
        {tab === "Subjects" &&
          data.subjects.map((s) => (
            <section className="card stack p-6" key={s.id}>
              <SubjectIcon name={s.name} />
              <div>
                <h2>
                  {s.name}
                  {!s.active && " (hidden)"}
                </h2>
                <p>{s.malay}</p>
              </div>
              <Button
                variant="outline"
                onClick={() => {
                  if (admin) edit(tab, s);
                  else {
                    setSubject(s.id);
                    setTab("Classes");
                  }
                }}
              >
                {admin ? "Edit subject" : "Find classes"}
              </Button>
            </section>
          ))}
      </div>
      {tab === "Classes" &&
        !data.classes.some(
          (c) => c.year === year && (!subject || c.subject === subject),
        ) && <p className="empty">No classes match this selection.</p>}
    </>
  );
}
/** Search student records and open the profile editor or class booking flow. */
export function Students({
  data,
  admin,
  edit,
  enrol,
  remind,
}: {
  data: Data;
  admin: boolean;
  edit: (s: Child) => void;
  enrol: (s: Child) => void;
  remind: (id: string) => void;
}) {
  const [q, setQ] = useState("");
  const parents = new Map(data.users.map((u) => [u.id, u]));
  return (
    <>
      {admin && (
        <input
          type="search"
          aria-label="Search families"
          placeholder="Find a student, parent or email…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
      )}
      <div className="cards">
        {data.students
          .filter((s) =>
            [s.name, parents.get(s.owner)?.name, parents.get(s.owner)?.email]
              .join(" ")
              .toLowerCase()
              .includes(q.trim().toLowerCase()),
          )
          .map((s) => (
            <section className="card stack p-6" key={s.id}>
              <div className="flex gap-3 items-center">
                <Avatar name={s.name} />
                <div>
                  <h2>{s.name}</h2>
                  <p>Year {s.year}</p>
                </div>
              </div>
              {admin && (
                <div className="break-all">
                  Parent · {parents.get(s.owner)?.name}
                  <em>{parents.get(s.owner)?.email}</em>
                </div>
              )}
              <p className="grow">
                {data.enrolments
                  .filter((e) => e.student === s.id && e.status === "CONFIRMED")
                  .flatMap((e) => e.snapshot.classes.map((c) => c.name))
                  .join(", ") || "No active classes"}
              </p>
              <div className="flex gap-2 flex-wrap">
                <Button variant="outline" onClick={() => edit(s)}>
                  Edit profile
                </Button>
                {admin ? (
                  <Button
                    disabled={!parents.get(s.owner)?.enabled}
                    onClick={() => remind(s.owner)}
                  >
                    Remind parent
                  </Button>
                ) : (
                  <Button onClick={() => enrol(s)}>Enrol</Button>
                )}
              </div>
            </section>
          ))}
      </div>
      {!data.students.length && (
        <p className="empty">Add a child to start choosing classes.</p>
      )}
    </>
  );
}
