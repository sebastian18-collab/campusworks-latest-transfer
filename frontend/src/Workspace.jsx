import { useState } from "react";
import {
  Send,
  BookOpenText,
  Bell,
  Upload,
  RefreshCw,
  Trash2,
  Plus,
} from "lucide-react";
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  CartesianGrid,
  XAxis,
  YAxis,
  Tooltip,
  LineChart,
  Line,
} from "recharts";
import {
  api,
  Modal,
  useSession,
  useLoad,
  useAction,
  Head,
  State,
  Empty,
  Field,
  Select,
  cats,
  date,
  Badge,
} from "./shared";
function GuideDownload({ id, name, version, children }) {
  const [busy, act] = useAction();
  return (
    <button
      type="button"
      className="light"
      disabled={busy}
      onClick={() =>
        act(async () => {
          const { data } = await api.get(
            "/knowledge/documents/" + id + "/content",
            { params: { version }, responseType: "blob" },
          );
          const url = URL.createObjectURL(data);
          const link = document.createElement("a");
          link.href = url;
          link.download = name;
          link.click();
          setTimeout(() => URL.revokeObjectURL(url), 10000);
        })
      }
    >
      {children}
    </button>
  );
}
export function Assistant() {
  const history = useLoad("/chatbot/history");
  const { user } = useSession();
  const [ref, lookup] = useState(""),
    live = useLoad(ref ? "/complaints?q=" + encodeURIComponent(ref) : null);
  const [busy, act] = useAction(),
    [q, set] = useState("");
  return (
    <>
      <Head eyebrow="CAMPUS SUPPORT" title="Maintenance assistant" />
      <form
        className="panel formpanel"
        onSubmit={(e) => {
          e.preventDefault();
          lookup(new FormData(e.currentTarget).get("ref").trim());
        }}
      >
        <Field label="Look up live complaint status">
          <input name="ref" required placeholder="Complaint reference" />
        </Field>
        <button>Find complaint</button>
        {ref && (
          <State {...live}>
            {live.data?.items.length ? (
              live.data.items.map((c) => (
                <a key={c.id} href={"/complaints/" + c.id}>
                  {c.complaint_reference} · {c.status}
                </a>
              ))
            ) : (
              <p>No matching complaint in your workspace.</p>
            )}
          </State>
        )}
      </form>
      <div className="panel spaced chat">
        <div className="intro">
          <BookOpenText />
          <h2>Ask the campus guides</h2>
        </div>
        <p className="muted">
          {user.role === "staff"
            ? "Search approved manuals, visit checklists and work documentation."
            : user.role === "admin"
              ? "Search campus guides, including drafts, or ask for the active staff count."
              : "Search approved campus guides for reporting, appointments and verification."}
        </p>
        <State {...history}>
          {!history.data?.length && (
            <Empty>Your questions and cited answers will appear here.</Empty>
          )}
          {history.data?.map((m) => (
            <article key={m.id}>
              <strong>{m.question}</strong>
              <p>{m.answer}</p>
              {m.sources.map((s, i) => (
                <GuideDownload
                  key={i}
                  id={s.document_id}
                  name={s.document}
                  version={s.identity}
                >
                  [{i + 1}] {s.document} · p. {s.page}
                  {s.draft ? " · Draft" : ""}
                </GuideDownload>
              ))}
            </article>
          ))}
        </State>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            act(async () => {
              await api.post("/chatbot/query", { question: q });
              set("");
              history.reload();
            });
          }}
        >
          <Field label="Your question">
            <textarea
              value={q}
              onChange={(e) => set(e.target.value)}
              required
              minLength={3}
              maxLength={1000}
              placeholder="How do I report a plumbing issue?"
            />
          </Field>
          <button disabled={busy}>
            <Send size={16} />
            {busy ? "Searching documents…" : "Send question"}
          </button>
        </form>
      </div>
    </>
  );
}
export function Notifications() {
  const res = useLoad("/notifications"),
    [busy, act] = useAction();
  const mark = (p) =>
    act(async () => {
      await api.patch("/notifications/" + p);
      res.reload();
    }, "Marked as read");
  return (
    <>
      <Head eyebrow="WORKSPACE" title="Notifications">
        <button
          disabled={busy}
          className="light"
          onClick={() => mark("read-all")}
        >
          Mark all as read
        </button>
      </Head>
      <section className="panel spaced">
        <State {...res}>
          {!res.data?.length && <Empty>You’re all caught up.</Empty>}
          {res.data?.map((n) => (
            <div className="item" key={n.id}>
              <Bell size={19} />
              <div>
                <h3>{n.title}</h3>
                <p>{n.message}</p>
                <small>{date(n.created_at)}</small>
              </div>
              {!n.is_read && (
                <button
                  className="light"
                  disabled={busy}
                  onClick={() => mark(n.id + "/read")}
                >
                  Mark read
                </button>
              )}
            </div>
          ))}
        </State>
      </section>
    </>
  );
}
export function Profile() {
  const { user, setUser } = useSession(),
    [busy, act] = useAction();
  return (
    <>
      <Head eyebrow="ACCOUNT" title="My profile" />
      <form
        className="panel formpanel"
        onSubmit={(e) => {
          e.preventDefault();
          const data = Object.fromEntries(new FormData(e.target));
          act(
            async () => setUser((await api.put("/auth/me", data)).data),
            "Profile saved",
          );
        }}
      >
        <Field label="Full name">
          <input name="name" required defaultValue={user.name} />
        </Field>
        <Field label="Email">
          <input readOnly value={user.email} />
        </Field>
        <p>Account role · {user.role}</p>
        <button disabled={busy}>Save profile</button>
      </form>
    </>
  );
}
export function Knowledge() {
  const docs = useLoad("/knowledge/documents"),
    [busy, act] = useAction(),
    [del, setDel] = useState(null),
    [editDoc, edit] = useState(null);
  return (
    <>
      <Head eyebrow="CAMPUS SUPPORT" title="Knowledge base">
        <button
          className="light"
          disabled={busy}
          onClick={() =>
            act(async () => {
              await api.post("/knowledge/reindex");
              docs.reload();
            }, "Documents re-indexed")
          }
        >
          <RefreshCw size={15} />
          Re-index
        </button>
      </Head>
      <form
        className="panel formpanel"
        onSubmit={(e) => {
          e.preventDefault();
          const f = e.target;
          const files = f.elements.docs.files;
          act(async () => {
            try {
              for (const file of files) {
                const body = new FormData();
                body.append("file", file);
                body.append("access", f.elements.access.value);
                body.append("approved", f.elements.approved.checked);
                await api.post("/knowledge/documents", body);
              }
            } finally {
              docs.reload();
            }
            f.reset();
          }, "Documents indexed");
        }}
      >
        <Field label="Campus guides and policies">
          <input required name="docs" type="file" multiple accept=".pdf,.txt" />
        </Field>
        <Field label="Document access">
          <Select
            name="access"
            items={["Admin-only", "Staff-only", "Public"]}
          />
        </Field>
        <label>
          <input type="checkbox" name="approved" defaultChecked /> Approved for
          assistant use
        </label>
        <small>PDF or UTF-8 text · 5 MB per document</small>
        <button disabled={busy}>
          <Upload size={15} />
          Upload and index
        </button>
      </form>
      <section className="panel spaced">
        <h2>Indexed documents</h2>
        <State {...docs}>
          {!docs.data?.length && <Empty>No documents uploaded.</Empty>}
          {docs.data?.map((d) => (
            <div className="item" key={d.id}>
              <BookOpenText size={21} />
              <div>
                <h3>{d.document_name}</h3>
                <small>
                  {d.indexing_status} · {d.access} ·{" "}
                  {d.approved ? "Approved" : "Draft"} · {date(d.created_at)}
                </small>
              </div>
              <GuideDownload id={d.id} name={d.document_name}>
                Download
              </GuideDownload>
              <button className="light" onClick={() => edit(d)}>
                Manage
              </button>
              <button
                className="light"
                aria-label={"Delete " + d.document_name}
                onClick={() => setDel(d)}
              >
                <Trash2 size={16} />
              </button>
            </div>
          ))}
        </State>
      </section>
      {editDoc && (
        <Modal label="Manage guide" onClose={() => edit(null)}>
          <form
            className="formpanel"
            onSubmit={(e) => {
              e.preventDefault();
              const f = new FormData(e.currentTarget);
              act(async () => {
                const replacement = f.get("replacement");
                if (replacement?.size) {
                  const form = new FormData();
                  form.append("file", replacement);
                  await api.put(
                    "/knowledge/documents/" + editDoc.id + "/content",
                    form,
                  );
                }
                await api.patch("/knowledge/documents/" + editDoc.id, {
                  document_name: f.get("name"),
                  access: f.get("access"),
                  approved: f.has("approved"),
                });
                edit(null);
                docs.reload();
              }, "Guide updated");
            }}
          >
            <h2>Manage guide</h2>
            <Field label="Replace document content (optional)">
              <input type="file" name="replacement" accept=".txt,.pdf" />
            </Field>
            <Field label="Document name">
              <input
                required
                name="name"
                defaultValue={editDoc.document_name}
              />
            </Field>
            <Field label="Access">
              <Select
                items={["Public", "Staff-only", "Admin-only"]}
                name="access"
                defaultValue={editDoc.access}
              />
            </Field>
            <label>
              <input
                name="approved"
                type="checkbox"
                defaultChecked={editDoc.approved}
              />{" "}
              Approved for assistant use
            </label>
            <button disabled={busy}>Save guide</button>
            <button type="button" className="light" onClick={() => edit(null)}>
              Cancel
            </button>
          </form>
        </Modal>
      )}
      {del && (
        <Modal label="Delete document" onClose={() => setDel(null)}>
          <h2>Delete {del.document_name}?</h2>
          <p>It will disappear from future assistant searches.</p>
          <div className="actions">
            <button className="light" onClick={() => setDel(null)}>
              Cancel
            </button>
            <button
              disabled={busy}
              onClick={() =>
                act(async () => {
                  await api.delete("/knowledge/documents/" + del.id);
                  setDel(null);
                  docs.reload();
                }, "Document removed")
              }
            >
              Delete document
            </button>
          </div>
        </Modal>
      )}
    </>
  );
}
export function Users() {
  const res = useLoad("/users"),
    [busy, act] = useAction(),
    [edit, set] = useState(null),
    [role, filter] = useState(""),
    [passwordUser, setPasswordUser] = useState(null);
  return (
    <>
      <Head eyebrow="ADMINISTRATION" title="People">
        <button
          onClick={() => {
            set({});
          }}
        >
          <Plus size={16} />
          Add student account
        </button>
      </Head>
      <div className="panel">
        <div className="filters">
          <select
            aria-label="Filter by role"
            onChange={(e) => filter(e.target.value)}
          >
            <option value="">All roles</option>
            {["student", "staff", "admin"].map((r) => (
              <option key={r}>{r}</option>
            ))}
          </select>
        </div>
        <State {...res}>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  {["Name", "Role", "Department", "Account", "Actions"].map(
                    (x) => (
                      <th key={x}>{x}</th>
                    ),
                  )}
                </tr>
              </thead>
              <tbody>
                {res.data
                  ?.filter((u) => !role || u.role === role)
                  .map((u) => (
                    <tr key={u.id}>
                      <td>
                        {u.name}
                        <small>{u.email}</small>
                      </td>
                      <td>{u.role}</td>
                      <td>{u.department || "—"}</td>
                      <td>
                        <Badge value={u.is_active ? "Active" : "Inactive"} />
                      </td>
                      <td>
                        <button className="light" onClick={() => set(u)}>
                          Edit
                        </button>
                        {u.role === "staff" && u.is_active && (
                          <button
                            className="light"
                            onClick={() => setPasswordUser(u)}
                          >
                            Set password
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        </State>
      </div>
      {passwordUser && (
        <Modal label="Set staff password" onClose={() => setPasswordUser(null)}>
          <form
            className="formpanel"
            onSubmit={(e) => {
              e.preventDefault();
              const password = new FormData(e.currentTarget).get("password");
              act(async () => {
                await api.put("/users/" + passwordUser.id + "/password", {
                  password,
                });
                setPasswordUser(null);
              }, "Password updated");
            }}
          >
            <h2>Set password · {passwordUser.name}</h2>
            <Field label="New password">
              <input
                type="password"
                name="password"
                minLength={10}
                maxLength={128}
                required
                autoComplete="new-password"
              />
            </Field>
            <button disabled={busy}>Save password</button>
            <button
              type="button"
              className="light"
              onClick={() => setPasswordUser(null)}
            >
              Cancel
            </button>
          </form>
        </Modal>
      )}
      {edit && (
        <Modal label="Manage account" onClose={() => set(null)}>
          <form
            className="formpanel"
            onSubmit={(e) => {
              e.preventDefault();
              const v = Object.fromEntries(new FormData(e.target));
              act(async () => {
                if (edit.id) await api.put("/users/" + edit.id, v);
                else await api.post("/users", { ...v, role: "student" });
                set(null);
                res.reload();
              }, "Account saved");
            }}
          >
            <h2>{edit.id ? "Manage account" : "Create student account"}</h2>
            <Field label="Name">
              <input name="name" required defaultValue={edit.name} />
            </Field>
            <Field label="Department">
              <input name="department" defaultValue={edit.department} />
            </Field>
            {!edit.id && (
              <>
                <Field label="Email">
                  <input type="email" name="email" required />
                </Field>
                <Field label="Password">
                  <input
                    type="password"
                    name="password"
                    autoComplete="new-password"
                    minLength={10}
                    maxLength={128}
                    required
                  />
                </Field>
              </>
            )}
            <div className="actions">
              <button disabled={busy}>Save account</button>
              <button type="button" className="light" onClick={() => set(null)}>
                Cancel
              </button>
            </div>
            {edit.id && (
              <button
                type="button"
                className="light"
                disabled={busy}
                onClick={() =>
                  act(async () => {
                    await api.patch("/users/" + edit.id + "/status", {
                      is_active: !edit.is_active,
                    });
                    set(null);
                    res.reload();
                  }, "Account status updated")
                }
              >
                {edit.is_active ? "Deactivate" : "Activate"} account
              </button>
            )}
          </form>
        </Modal>
      )}
    </>
  );
}
function Chart({ title, values, trend = false, staff = false }) {
  const data = staff
    ? values
    : Object.entries(values).map(([name, value]) => ({ name, value }));
  const C = trend ? LineChart : BarChart;
  return (
    <section className="panel spaced">
      <h2>{title}</h2>
      {data.length ? (
        <ResponsiveContainer width="100%" height={230}>
          <C data={data} margin={{ top: 18, right: 12, left: -20, bottom: 22 }}>
            <CartesianGrid vertical={false} stroke="#dae4df" />
            <XAxis
              dataKey="name"
              tick={{ fontSize: 10 }}
              interval={0}
              angle={-14}
              textAnchor="end"
            />
            <YAxis tick={{ fontSize: 11 }} />
            <Tooltip />
            {trend ? (
              <Line dataKey="value" stroke="#23685d" strokeWidth={3} />
            ) : staff ? (
              <>
                <Bar dataKey="open" fill="#be9b52" />
                <Bar dataKey="completed" fill="#277667" />
              </>
            ) : (
              <Bar dataKey="value" fill="#277667" radius={[4, 4, 0, 0]} />
            )}
          </C>
        </ResponsiveContainer>
      ) : (
        <Empty>No records in this period.</Empty>
      )}
    </section>
  );
}
export function Analytics() {
  const [filters, set] = useState({});
  const res = useLoad("/dashboard/analytics?" + new URLSearchParams(filters)),
    d = res.data;
  return (
    <>
      <Head eyebrow="ADMINISTRATION" title="Maintenance analytics" />
      <form
        className="panel filters"
        onSubmit={(e) => {
          e.preventDefault();
          set(
            Object.fromEntries([...new FormData(e.target)].filter((x) => x[1])),
          );
        }}
      >
        {[
          ["start", "From", "date"],
          ["end", "Through", "date"],
          ["building", "Building", "text"],
          ["department", "Department", "text"],
        ].map(([k, l, t]) => (
          <Field key={k} label={l}>
            <input type={t} name={k} />
          </Field>
        ))}
        <Field label="Category">
          <select name="category">
            <option value="">All categories</option>
            {cats.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </Field>
        <button>Apply filters</button>
      </form>
      <State {...res}>
        {d && (
          <>
            <div className="metricgrid">
              {[
                ["total", "Total"],
                ["pending", "Pending"],
                ["assigned", "Assigned"],
                ["in_progress", "In progress"],
                ["resolved", "Resolved"],
                ["critical", "Critical"],
                ["overdue", "Overdue"],
                ["average_hours", "Avg. resolution (hrs)"],
                ["resolution_rate", "Resolution rate (%)"],
                ["average_rating", "Avg. feedback (/5)"],
              ].map(([k, l]) => (
                <div className="metric" key={k}>
                  <small>{l}</small>
                  <strong>{d[k] ?? "—"}</strong>
                </div>
              ))}
            </div>
            <div className="chartgrid">
              {[
                ["category", "Complaints by category"],
                ["status", "Complaints by status"],
                ["priority", "Priority distribution"],
                ["building", "Complaints by building"],
                ["monthly", "Monthly complaints"],
                ["resolution_hours", "Resolution time (hours)"],
                ["staff", "Staff workload and completions"],
              ].map(([k, l]) => (
                <Chart
                  key={k}
                  title={l}
                  values={d[k]}
                  trend={["monthly", "resolution_hours"].includes(k)}
                  staff={k === "staff"}
                />
              ))}
            </div>
          </>
        )}
      </State>
    </>
  );
}
