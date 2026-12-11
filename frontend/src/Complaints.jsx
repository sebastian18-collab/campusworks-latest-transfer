import { Maintenance, StaffBoard, stamp } from "./Maintenance";
import { useState, useEffect } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  Search,
  Plus,
  ChevronRight,
  ArrowLeft,
  ClipboardList,
  Clock3,
  CircleCheck,
  TriangleAlert,
  MapPin,
  Paperclip,
} from "lucide-react";
import {
  api,
  useSession,
  useLoad,
  useAction,
  Field,
  Select,
  Head,
  Badge,
  Empty,
  State,
  cats,
  priorities,
  statuses,
  date,
} from "./shared";
export function Listing({ compact = false, completed = false }) {
  const { user } = useSession();
  const [filters, set] = useState({}),
    [page, setPage] = useState(1);
  const params = new URLSearchParams({
    ...filters,
    page,
    size: compact ? 5 : 15,
    ...(completed ? { completed: true } : {}),
  });
  const { data, error } = useLoad("/complaints?" + params);
  function filter(k, v) {
    set((f) => {
      const n = { ...f };
      if (v) n[k] = v;
      else delete n[k];
      return n;
    });
    setPage(1);
  }
  return (
    <section>
      {!compact && (
        <Head
          eyebrow="SERVICE DESK"
          title={
            completed
              ? "Completed tasks"
              : user.role === "student"
                ? "My complaints"
                : user.role === "staff"
                  ? "Assigned complaints"
                  : "All complaints"
          }
        >
          {user.role === "student" && (
            <Link className="button" to="/submit">
              <Plus size={16} /> New complaint
            </Link>
          )}
        </Head>
      )}
      <div className="panel">
        {compact ? (
          <div className="panelhead">
            <h2>Recent complaints</h2>
            <Link to="/complaints">
              View all <ChevronRight size={15} />
            </Link>
          </div>
        ) : (
          <div className="filters">
            <label className="searchbox">
              <Search size={16} />
              <input
                aria-label="Search complaints"
                placeholder="Search complaints…"
                value={filters.q || ""}
                onChange={(e) => filter("q", e.target.value)}
              />
            </label>
            {[
              ["status", statuses],
              ["priority", priorities],
              ["category", cats],
            ].map(([key, opts]) => (
              <select
                aria-label={key}
                key={key}
                onChange={(e) => filter(key, e.target.value)}
              >
                <option value="">
                  All{" "}
                  {key === "priority"
                    ? "priorities"
                    : key === "category"
                      ? "categories"
                      : "statuses"}
                </option>
                {opts.map((x) => (
                  <option key={x}>{x}</option>
                ))}
              </select>
            ))}
            <select
              aria-label="Deadline"
              onChange={(e) => filter("overdue_only", e.target.value)}
            >
              <option value="">All deadlines</option>
              <option value="true">Overdue only</option>
            </select>
            <select
              aria-label="Sort"
              onChange={(e) => filter("sort", e.target.value)}
            >
              <option value="newest">Newest first</option>
              <option value="oldest">Oldest first</option>
              <option value="priority">Priority first</option>
            </select>
          </div>
        )}
        <State data={data} error={error}>
          {data?.items.length ? (
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    <th>Complaint</th>
                    <th>Location</th>
                    <th>Priority</th>
                    <th>Status</th>
                    <th>Submitted</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((c) => (
                    <tr key={c.id}>
                      <td>
                        <Link to={"/complaints/" + c.id}>{c.title}</Link>
                        <small>{c.complaint_reference}</small>
                      </td>
                      <td>{c.building}</td>
                      <td>
                        <Badge value={c.priority} />
                      </td>
                      <td>
                        <Badge value={c.status} />
                        {c.overdue && <small className="urgent">Overdue</small>}
                      </td>
                      <td>{date(c.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty>No complaints match this view.</Empty>
          )}
          {!compact && data && (
            <div className="pager">
              <span>{data.total} complaints</span>
              <button
                className="light"
                disabled={page === 1}
                onClick={() => setPage(page - 1)}
              >
                Previous
              </button>
              <span>{page}</span>
              <button
                className="light"
                disabled={page * 15 >= data.total}
                onClick={() => setPage(page + 1)}
              >
                Next
              </button>
            </div>
          )}
        </State>
      </div>
    </section>
  );
}
export function Dashboard() {
  const { user } = useSession();
  const { data, error } = useLoad("/dashboard/" + user.role);
  return (
    <>
      <Head
        eyebrow="WORKSPACE OVERVIEW"
        title={"Welcome, " + user.name.split(" ")[0]}
      >
        {user.role === "student" && (
          <Link className="button" to="/submit">
            <Plus size={16} />
            Report an issue
          </Link>
        )}
      </Head>
      <State data={data} error={error}>
        <div className="metricgrid">
          {[
            [ClipboardList, "Total complaints", "total"],
            [Clock3, "In progress", "in_progress"],
            [TriangleAlert, "Overdue", "overdue"],
            [CircleCheck, "Resolved", "resolved"],
          ].map(([Icon, label, key]) => (
            <div className="metric" key={key}>
              <Icon size={20} />
              <small>{label}</small>
              <strong>{data?.[key]}</strong>
            </div>
          ))}
        </div>
      </State>
      {user.role === "staff" ? <StaffBoard /> : <Listing compact />}
    </>
  );
}
const fields = [
  ["title", "Complaint title"],
  ["building", "Building"],
  ["floor", "Floor"],
  ["room_number", "Room number"],
  ["location", "Additional location details"],
];
export function TicketForm() {
  const nav = useNavigate();
  const [busy, act] = useAction();
  return (
    <form
      className="panel formpanel"
      onSubmit={(e) => {
        e.preventDefault();
        const form = new FormData(e.target);
        const file = form.get("image");
        form.delete("image");
        const values = Object.fromEntries(form);
        if (!values.preferred_date) delete values.preferred_date;
        act(async () => {
          let r;
          if (file?.size) {
            const body = new FormData();
            body.append("payload", JSON.stringify(values));
            body.append("file", file);
            r = await api.post("/complaints/with-image", body);
          } else r = await api.post("/complaints", values);
          nav("/complaints/" + r.data.id);
        }, "Complaint submitted");
      }}
    >
      <h2>Issue details</h2>
      {fields.map(([k, label]) => (
        <Field key={k} label={label}>
          <input
            name={k}
            required={k !== "location"}
            maxLength={k === "location" ? 300 : 160}
          />
        </Field>
      ))}
      <Field label="Preferred maintenance date">
        <input type="date" name="preferred_date" />
      </Field>
      <Field label="Preferred time window (UTC)">
        <select name="preferred_window">
          <option value="">No preference</option>
          {[
            "08:00–10:00",
            "10:00–12:00",
            "12:00–14:00",
            "14:00–16:00",
            "16:00–18:00",
          ].map((t) => (
            <option key={t}>{t}</option>
          ))}
        </select>
      </Field>
      <Field label="Access availability">
        <input name="access_availability" maxLength={160} />
      </Field>
      <Field label="Access instructions">
        <textarea name="access_instructions" maxLength={500} />
      </Field>
      <small>
        Your preferences are shared with assigned staff. You will be asked to
        confirm the proposed appointment.
      </small>
      <Field label="Description">
        <textarea
          name="description"
          required
          minLength="5"
          maxLength="5000"
          rows="4"
        />
      </Field>
      {
        <Field label="Issue photo (optional, up to 5 MB)">
          <input
            name="image"
            type="file"
            accept="image/png,image/jpeg,image/webp"
          />
        </Field>
      }
      <button disabled={busy}>{busy ? "Saving…" : "Submit complaint"}</button>
    </form>
  );
}
function Photo({ id }) {
  const [url, set] = useState(""),
    [failed, fail] = useState(false);
  useEffect(() => {
    let live = true,
      src;
    api
      .get("/complaints/" + id + "/image", { responseType: "blob" })
      .then((r) => {
        if (live) {
          src = URL.createObjectURL(r.data);
          set(src);
        }
      })
      .catch(() => fail(true));
    return () => {
      live = false;
      if (src) URL.revokeObjectURL(src);
    };
  }, [id]);
  return failed ? (
    <p>Image unavailable.</p>
  ) : url ? (
    <img className="issuephoto" src={url} alt="Attached maintenance issue" />
  ) : (
    <Paperclip />
  );
}
export function Detail() {
  const { id } = useParams(),
    { user } = useSession(),
    path = "/complaints/" + id;
  const c = useLoad(path),
    h = useLoad(path + "/history");
  const [busy, act] = useAction();
  const v = c.data;
  const refresh = () => {
    c.reload();
    h.reload();
  };
  const perform = (method, suffix, payload) =>
    act(async () => {
      await api[method](path + suffix, payload);
      refresh();
    }, "Complaint updated");
  return (
    <>
      <Link className="back" to="/complaints">
        <ArrowLeft size={15} /> Complaints
      </Link>
      <State data={v} error={c.error}>
        {v && (
          <>
            <Head eyebrow={v.complaint_reference} title={v.title}>
              <Badge value={v.status} />
            </Head>
            <div className="detailgrid">
              <div>
                <section className="panel spaced">
                  <div className="panelhead">
                    <h2>Issue details</h2>
                    <Badge value={v.priority} />
                  </div>
                  <p>{v.description}</p>
                  <p className="muted">
                    <MapPin size={16} /> {v.building} · Floor {v.floor} · Room{" "}
                    {v.room_number} {v.location}
                  </p>
                  {v.has_image && <Photo id={id} />}
                  <dl>
                    <dt>Category</dt>
                    <dd>{v.category}</dd>
                    <dt>Submitted</dt>
                    <dd>{date(v.created_at)}</dd>
                    {v.resolution_notes && (
                      <>
                        <dt>Resolution notes</dt>
                        <dd>{v.resolution_notes}</dd>
                      </>
                    )}
                  </dl>
                </section>
                <section className="panel spaced">
                  <h2>Classification recommendation</h2>
                  <small>{v.classification_source}</small>
                  <p>{v.ai_summary}</p>
                  <dl>
                    <dt>Category</dt>
                    <dd>{v.predicted_category}</dd>
                    <dt>Priority</dt>
                    <dd>{v.predicted_priority}</dd>
                    <dt>Department</dt>
                    <dd>{v.recommended_department}</dd>
                  </dl>
                </section>
                {user.role === "admin" && (
                  <form
                    className="panel formpanel"
                    onSubmit={(e) => {
                      e.preventDefault();
                      perform(
                        "patch",
                        "/priority",
                        Object.fromEntries(new FormData(e.target)),
                      );
                    }}
                  >
                    <h2>Review classification</h2>
                    <Field label="Category">
                      <Select
                        items={cats}
                        name="category"
                        defaultValue={v.category}
                      />
                    </Field>
                    <Field label="Priority">
                      <Select
                        items={priorities}
                        name="priority"
                        defaultValue={v.priority}
                      />
                    </Field>
                    <button disabled={busy}>Save classification</button>
                  </form>
                )}
                <Maintenance ticket={v} refresh={refresh} />
                {v.feedback_rating ? (
                  <p className="panel spaced">
                    Student rating · {v.feedback_rating}/5
                  </p>
                ) : (
                  user.role === "student" &&
                  v.resolved_at && (
                    <form
                      className="panel formpanel"
                      onSubmit={(e) => {
                        e.preventDefault();
                        const f = new FormData(e.target);
                        perform("post", "/feedback", {
                          rating: Number(f.get("rating")),
                          comment: f.get("comment"),
                        });
                      }}
                    >
                      <h2>Rate the repair</h2>
                      <Field label="Rating">
                        <Select name="rating" items={[5, 4, 3, 2, 1]} />
                      </Field>
                      <Field label="Feedback">
                        <textarea name="comment" />
                      </Field>
                      <button disabled={busy}>Submit feedback</button>
                    </form>
                  )
                )}
              </div>
              <aside className="panel spaced timeline">
                <h2>Status timeline</h2>
                <State {...h}>
                  {h.data?.map((x) => (
                    <article key={x.id}>
                      <strong>
                        {x.previous_status && x.previous_status !== x.new_status
                          ? x.previous_status + " → "
                          : ""}
                        {x.new_status}
                      </strong>
                      <p>{x.remarks}</p>
                      <small>
                        #{x.id} · {x.actor_name} · {x.actor_role} ·{" "}
                        {stamp(x.created_at)}
                      </small>
                    </article>
                  ))}
                </State>
              </aside>
            </div>
          </>
        )}
      </State>
    </>
  );
}
