import { useState, useEffect } from "react";
import { Link } from "react-router-dom";
import {
  api,
  Field,
  State,
  Empty,
  Badge,
  useLoad,
  useSession,
  useAction,
} from "./shared";

export const labels = {
  title: "Complaint title",
  description: "Description",
  building: "Building",
  floor: "Floor",
  room_number: "Room number",
  location: "Additional location details",
  preferred_date: "Preferred date",
  preferred_window: "Preferred time window",
  access_availability: "Access availability",
  access_instructions: "Access instructions",
};
export const stamp = (value) =>
  value
    ? new Date(value + "Z").toLocaleString(undefined, {
        dateStyle: "medium",
        timeStyle: "short",
        timeZone: "UTC",
      }) + " UTC"
    : "—";

function Action({ title, button, fields = [], submit, busy }) {
  return (
    <form
      className="panel formpanel"
      onSubmit={(e) => {
        e.preventDefault();
        submit(new FormData(e.currentTarget));
      }}
    >
      <h2>{title}</h2>
      {fields.map(
        ({
          name,
          label,
          type = "text",
          options,
          required = true,
          value = "",
          max,
        }) => (
          <Field label={label} key={name}>
            {options ? (
              <select name={name} required={required} defaultValue={value}>
                {options.map(([v, l]) => (
                  <option key={v} value={v}>
                    {l}
                  </option>
                ))}
              </select>
            ) : type === "textarea" ? (
              <textarea
                name={name}
                required={required}
                defaultValue={value}
                maxLength={max || 2000}
              />
            ) : (
              <input
                name={name}
                type={type}
                defaultValue={type === "file" ? undefined : value}
                required={required}
                accept={
                  type === "file"
                    ? "image/jpeg,image/png,image/webp"
                    : undefined
                }
                multiple={type === "file"}
              />
            )}
          </Field>
        ),
      )}
      <button disabled={busy}>{button}</button>
    </form>
  );
}

export function ProtectedPhoto({ path, label }) {
  const [url, set] = useState(""),
    [error, fail] = useState(false);
  useEffect(() => {
    let alive = true,
      src;
    api
      .get(path, { responseType: "blob" })
      .then((r) => {
        if (alive) {
          src = URL.createObjectURL(r.data);
          set(src);
        }
      })
      .catch(() => {
        if (alive) fail(true);
      });
    return () => {
      alive = false;
      if (src) URL.revokeObjectURL(src);
    };
  }, [path]);
  return error ? (
    <p>Photo unavailable.</p>
  ) : url ? (
    <img className="issuephoto" src={url} alt={label} />
  ) : (
    <p>Loading photo…</p>
  );
}

function Agenda({ schedule }) {
  return (
    <section className="panel spaced">
      <h2>Staff schedule</h2>
      <p className="muted">
        Recorded proposals and confirmed appointments. Times in UTC.
      </p>
      <State {...schedule}>
        {schedule.data?.map((p) => (
          <article className="scheduleRow" key={p.id}>
            <strong>{p.name}</strong> · {p.department} · {p.workload} open
            {p.appointments.length ? (
              p.appointments.map((a) => (
                <p key={a.id}>
                  <Link to={"/complaints/" + a.complaint_id}>
                    {stamp(a.starts_at)} – {stamp(a.ends_at)} · {a.status}
                  </Link>
                </p>
              ))
            ) : (
              <small>No appointments recorded.</small>
            )}
          </article>
        ))}
      </State>
    </section>
  );
}

export function StaffBoard() {
  const data = useLoad("/staff/tasks"),
    agenda = useLoad("/schedule");
  const [tab, setTab] = useState("My assigned complaints");
  const groups = {
    "My assigned complaints": null,
    "Appointment requests": ["Assigned", "Appointment Proposed"],
    "Scheduled tasks": ["Scheduled"],
    "In progress tasks": ["In Progress"],
    "Awaiting student confirmation": [
      "Awaiting Student Confirmation",
      "Resolved",
    ],
    "Completed tasks": ["Awaiting Admin Closure", "Closed"],
  };
  const rows = data.data?.filter(
    (c) => !groups[tab] || groups[tab].includes(c.status),
  );
  return (
    <>
      <section className="panel spaced">
        <h2>My maintenance work</h2>
        <div className="queueTabs">
          {Object.keys(groups).map((k) => (
            <button
              key={k}
              type="button"
              className={tab === k ? "" : "light"}
              aria-pressed={tab === k}
              onClick={() => setTab(k)}
            >
              {k}
            </button>
          ))}
        </div>
        <State {...data}>
          {rows?.length ? (
            rows.map((c) => (
              <article className="scheduleRow" key={c.id}>
                <Link to={"/complaints/" + c.id}>
                  <strong>{c.title}</strong> · {c.complaint_reference}
                </Link>
                <p>{c.description}</p>
                <small>
                  {c.category} · {c.priority} · {c.building}, floor {c.floor},
                  room {c.room_number}
                </small>
                <Badge value={c.status} />
                <p>
                  Preferred: {c.preferred_date || "Unspecified"}{" "}
                  {c.preferred_window}
                </p>
                {c.appointment && (
                  <p>
                    {c.appointment.status}: {stamp(c.appointment.starts_at)} –{" "}
                    {stamp(c.appointment.ends_at)}
                  </p>
                )}
                <Link to={"/complaints/" + c.id}>
                  Open task and progress history
                </Link>
              </article>
            ))
          ) : (
            <Empty>No tasks in this view.</Empty>
          )}
        </State>
      </section>
      <Agenda schedule={agenda} />
    </>
  );
}

export function Maintenance({ ticket: c, refresh }) {
  const { user } = useSession(),
    base = "/complaints/" + c.id,
    w = useLoad(base + "/workflow");
  const admin = user.role === "admin",
    staff = user.role === "staff",
    student = user.role === "student";
  const schedule = useLoad(student ? null : "/schedule"),
    [busy, act] = useAction();
  const [choice, choose] = useState(""),
    [editing, setEditing] = useState(false);
  const send = (method, path, body) =>
    act(async () => {
      await api[method](base + path, body);
      refresh();
      w.reload();
      schedule.reload();
    }, "Complaint updated");
  const post = (path, body) => send("post", path, body);
  const step = (status, remarks = "") =>
    send("patch", "/status", { status, remarks });
  const action = (title, button, fields, submit) => (
    <Action {...{ title, button, fields, submit, busy }} />
  );
  const reason = { name: "reason", label: "Reason", type: "textarea" };
  const live = [
    "Assigned",
    "Appointment Proposed",
    "Scheduled",
    "In Progress",
  ].includes(c.status);
  const assignable = live || ["Under Review", "Reopened"].includes(c.status);
  const slot = w.data?.appointments.findLast((a) => a.status === "Proposed");
  const times = (c.preferred_window || "").match(/(\d\d:\d\d).*?(\d\d:\d\d)/);
  const preferred = (i) =>
    c.preferred_date && times ? c.preferred_date + "T" + times[i] : "";
  return (
    <State {...w}>
      {w.data && (
        <>
          <section className="panel spaced">
            <h2>Visit preferences</h2>
            <dl>
              {[
                "preferred_date",
                "preferred_window",
                "access_availability",
                "access_instructions",
              ].map((k) => (
                <div key={k}>
                  <dt>{labels[k]}</dt>
                  <dd>{c[k] || "Unspecified"}</dd>
                </div>
              ))}
            </dl>
            <p>Assigned staff · {w.data.assigned_staff || "Unassigned"}</p>
            <details>
              <summary>Original submitted details</summary>
              <dl>
                {Object.entries(w.data.original).map(([k, v]) => (
                  <div key={k}>
                    <dt>{labels[k]}</dt>
                    <dd>{v || "—"}</dd>
                  </div>
                ))}
              </dl>
            </details>
          </section>
          {c.review_location && (
            <section className="panel spaced warn">
              <h2>Location or access details changed</h2>
              <p>
                Work is paused pending staff acknowledgement. Review the applied
                changes below.
              </p>
              {staff && (
                <button
                  disabled={busy}
                  onClick={() => post("/acknowledge", {})}
                >
                  Acknowledge corrected details
                </button>
              )}
            </section>
          )}
          <section className="panel spaced">
            <h2>Correction requests</h2>
            {!w.data.corrections.length && <p>No corrections requested.</p>}
            {w.data.corrections.map((r) => (
              <article className="scheduleRow" key={r.id}>
                <strong>
                  {labels[r.field]} · {r.status}
                </strong>
                <p>
                  {r.original || "Empty"} → {r.proposed || "Empty"}
                </p>
                <p>{r.reason}</p>
                {admin && r.status === "Pending" && (
                  <>
                    <button
                      disabled={busy}
                      onClick={() =>
                        post("/corrections/" + r.id + "/decision", {
                          accept: true,
                        })
                      }
                    >
                      Approve correction
                    </button>
                    {action(
                      "Reject request",
                      "Reject correction",
                      [reason],
                      (f) =>
                        post("/corrections/" + r.id + "/decision", {
                          accept: false,
                          reason: f.get("reason"),
                        }),
                    )}
                  </>
                )}
                {student &&
                  r.status === "Approved" &&
                  action(
                    "Apply approved change",
                    "Submit approved correction",
                    [
                      {
                        name: "value",
                        label: labels[r.field],
                        value: r.proposed,
                        required: !!r.proposed,
                      },
                    ],
                    (f) =>
                      post("/corrections/" + r.id + "/apply", {
                        value: f.get("value"),
                      }),
                  )}
              </article>
            ))}
            {student &&
              (live ||
                ["Submitted", "Under Review", "Reopened"].includes(
                  c.status,
                )) && (
                <>
                  <button
                    className="light"
                    onClick={() => setEditing(!editing)}
                  >
                    Request correction
                  </button>
                  {editing &&
                    action(
                      "Request a correction",
                      "Send correction request",
                      [
                        {
                          name: "field",
                          label: "Field to correct",
                          options: Object.entries(labels),
                        },
                        {
                          name: "value",
                          label: "Proposed new value",
                          type: "textarea",
                          max: 5000,
                          required: false,
                        },
                        reason,
                      ],
                      (f) => post("/corrections", Object.fromEntries(f)),
                    )}
                </>
              )}
          </section>
          {admin && ["Submitted", "Reopened"].includes(c.status) && (
            <button disabled={busy} onClick={() => step("Under Review")}>
              Move to Under Review
            </button>
          )}
          {admin && assignable && (
            <>
              <Agenda schedule={schedule} />
              {action(
                "Staff assignment",
                c.assigned_staff_id ? "Assign or reassign" : "Assign complaint",
                [
                  {
                    name: "staff",
                    label: "Assign maintenance staff",
                    options: [
                      ["", "Select staff member"],
                      ...(schedule.data || []).map((p) => [
                        p.id,
                        p.name + " · " + p.department,
                      ]),
                    ],
                  },
                ],
                (f) =>
                  send("patch", "/assign", {
                    staff_id: Number(f.get("staff")),
                  }),
              )}
            </>
          )}
          <section className="panel spaced">
            <h2>Appointment history</h2>
            {w.data.appointments.length ? (
              w.data.appointments.map((a) => (
                <article className="scheduleRow" key={a.id}>
                  <strong>{a.status}</strong>
                  <p>
                    {stamp(a.starts_at)} – {stamp(a.ends_at)}
                  </p>
                  <p>{a.message}</p>
                </article>
              ))
            ) : (
              <p>No appointment has been proposed.</p>
            )}
          </section>
          {staff && live && !c.review_location && (
            <>
              <Agenda schedule={schedule} />
              {action(
                "Schedule a visit",
                "Propose appointment",
                [
                  {
                    name: "start",
                    label: "Appointment start (UTC)",
                    type: "datetime-local",
                    value: preferred(1),
                  },
                  {
                    name: "end",
                    label: "Appointment end (UTC)",
                    type: "datetime-local",
                    value: preferred(2),
                  },
                  {
                    name: "message",
                    label: "Appointment message",
                    type: "textarea",
                    required: ["In Progress", "Scheduled"].includes(c.status),
                  },
                ],
                (f) =>
                  post("/appointments", {
                    starts_at: f.get("start") + ":00Z",
                    ends_at: f.get("end") + ":00Z",
                    message: f.get("message"),
                  }),
              )}
            </>
          )}
          {student && slot && !c.review_location && (
            <section className="panel spaced">
              <h2>Proposed visit</h2>
              <button
                disabled={busy}
                onClick={() =>
                  post("/appointments/" + slot.id + "/decision", {
                    accept: true,
                  })
                }
              >
                Accept appointment
              </button>
              {action(
                "Request another time",
                "Request another time",
                [{ ...reason, required: false }],
                (f) =>
                  post("/appointments/" + slot.id + "/decision", {
                    accept: false,
                    reason: f.get("reason"),
                  }),
              )}
            </section>
          )}
          {staff && c.status === "Scheduled" && !c.review_location && (
            <button disabled={busy} onClick={() => step("In Progress")}>
              Start task
            </button>
          )}
          {staff &&
            live &&
            action(
              "Progress or delay",
              "Add progress note",
              [{ ...reason, label: "Progress notes" }],
              (f) => post("/progress", { reason: f.get("reason") }),
            )}
          {staff &&
            c.status === "In Progress" &&
            !c.review_location &&
            action(
              "Completion evidence",
              "Submit work completed",
              [
                { name: "notes", label: "Resolution notes", type: "textarea" },
                {
                  name: "files",
                  label: "Completion photos (up to four)",
                  type: "file",
                  required: false,
                },
              ],
              (f) => {
                if (!f.get("files")?.size) f.delete("files");
                post("/completion", f);
              },
            )}
          {!!w.data.evidence.length && (
            <section className="panel spaced">
              <h2>Completion photographs</h2>
              {w.data.evidence.map((e) => (
                <figure key={e.id}>
                  <ProtectedPhoto
                    path={base + "/evidence/" + e.id}
                    label="Staff completion evidence"
                  />
                  <figcaption>
                    {stamp(e.created_at)} · timeline entry #{e.history_id}
                  </figcaption>
                </figure>
              ))}
            </section>
          )}
          {student &&
            ["Awaiting Student Confirmation", "Resolved"].includes(
              c.status,
            ) && (
              <section className="panel spaced">
                <h2>Verify the repair</h2>
                <p>{c.resolution_notes}</p>
                <div className="actions">
                  <button
                    disabled={busy}
                    onClick={() => step("Awaiting Admin Closure")}
                  >
                    Confirm resolved
                  </button>
                  <button className="light" onClick={() => choose("reopen")}>
                    Not resolved
                  </button>
                </div>
                {choice === "reopen" &&
                  action(
                    "Return for further work",
                    "Reopen complaint",
                    [reason],
                    (f) => step("Reopened", f.get("reason")),
                  )}
              </section>
            )}
          {admin && c.status === "Awaiting Admin Closure" && (
            <>
              {action(
                "Final closure",
                "Approve final closure",
                [{ ...reason, label: "Closure notes" }],
                (f) => step("Closed", f.get("reason")),
              )}
              {action(
                "Return for further work",
                "Reopen complaint",
                [reason],
                (f) => step("Reopened", f.get("reason")),
              )}
            </>
          )}
        </>
      )}
    </State>
  );
}
