import { useState } from "react";
import {
  CalendarClock,
  Download,
  MailPlus,
  SlidersHorizontal,
} from "lucide-react";
import { Data, Run } from "@/lib/data";
import {
  dashboardData,
  downloadCsv,
  meetingReport,
  dueSoon,
  monthMY,
} from "@/lib/report";
import { Button } from "./ui/button";
import Renewals from "./renewals";
import { Milo } from "./milo";
import { Family, Overview } from "./dashboard";

type HomeProps = React.ComponentProps<typeof Family> & {
  admin: boolean;
  technical: boolean;
  busy: boolean;
  run: Run;
  demo: boolean;
  mail: string;
  remind: () => void;
  renew: (ref: string) => void;
};

export function Home(props: HomeProps) {
  const { admin, data, technical, remind, mail } = props;
  const [student, setStudent] = useState("");
  const [month, setMonth] = useState("");
  const filtered = dashboardData(data, month, student);
  const soon = dueSoon(filtered);
  const names = new Map(data.users.map((u) => [u.id, u.name]));
  const months = Array.from(
    new Set([
      monthMY(new Date().toISOString()),
      ...data.enrolments.map((e) => monthMY(e.confirmed || e.created_at)),
      ...data.renewals.map((r) => monthMY(r.end)),
    ]),
  )
    .sort()
    .reverse();
  const heading = (
    <section className="card filter-bar">
      <div className="flex gap-2 items-center">
        <SlidersHorizontal size={17} /> <b>Filters</b>
      </div>
      <label>
        <span className="sr-only">Month</span>
        <select value={month} onChange={(e) => setMonth(e.target.value)}>
          <option value="">All months</option>
          {months.map((m) => (
            <option value={m} key={m}>
              {new Date(m + "-01T00:00:00Z").toLocaleDateString("en-GB", {
                month: "long",
                year: "numeric",
                timeZone: "Asia/Kuala_Lumpur",
              })}
            </option>
          ))}
        </select>
      </label>
      <label className="min-w-0">
        <span className="sr-only">Filter by student</span>
        <select value={student} onChange={(e) => setStudent(e.target.value)}>
          <option value="">{admin ? "All students" : "All children"}</option>
          {data.students.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
              {admin ? " · " + names.get(s.owner) : ""}
            </option>
          ))}
        </select>
      </label>
      {(student || month) && (
        <button
          className="link"
          onClick={() => {
            setStudent("");
            setMonth("");
          }}
        >
          Reset
        </button>
      )}
      {admin && (
        <Button
          variant="outline"
          className="sm:ml-auto"
          onClick={() =>
            downloadCsv(
              "EduFlow-meeting-" + (month || "all"),
              meetingReport(
                filtered,
                month,
                data.students.find((s) => s.id === student)?.name || "",
              ),
            )
          }
        >
          <Download size={16} />
          Export meeting CSV
        </Button>
      )}
      {month && (
        <em className="w-full">
          Bookings use the payment date or, if unpaid, the booking date.
          Renewals use the end date. All dates are in MYT.
        </em>
      )}
    </section>
  );
  if (!admin)
    return (
      <Family {...props} data={filtered}>
        {heading}
        <Renewals
          {...props}
          data={{ ...filtered, enrolments: data.enrolments }}
        />
      </Family>
    );
  return (
    <>
      <section className="staff-banner">
        <Milo />
        <div className="relative">
          <span>
            {technical ? "System administration" : "Centre operations"}
          </span>
          <h1>Tuition overview</h1>
          <p>
            Welcome back, {props.name}.{" "}
            {mail === "Mailpit"
              ? "Demo emails go to Mailpit."
              : mail === "SMTP"
                ? "Email delivery is configured."
                : "SMTP is not configured."}
          </p>
          <div className="flex gap-3 flex-wrap mt-4">
            <Button onClick={remind}>
              <MailPlus size={17} />
              Remind parent
            </Button>
            {mail === "Mailpit" && (
              <Button variant="outline" asChild>
                <a
                  href="http://localhost:8025"
                  target="_blank"
                  rel="noreferrer"
                >
                  Open test inbox
                </a>
              </Button>
            )}
          </div>
        </div>
      </section>
      {heading}
      <section className="card expiry-card">
        <div className="row flex-wrap">
          <div className="flex items-center gap-3">
            <CalendarClock size={21} />
            <h2>
              {soon.length}{" "}
              {soon.length === 1 ? "subscription" : "subscriptions"} ending
              within 7 days
            </h2>
          </div>
          <button className="link" onClick={() => props.go("Enrolments")}>
            All renewals →
          </button>
        </div>
        {soon.length > 0 && (
          <Renewals
            {...props}
            data={{ ...filtered, enrolments: data.enrolments, renewals: soon }}
            demo={false}
          />
        )}
      </section>
      <Overview {...props} data={filtered} />
    </>
  );
}
