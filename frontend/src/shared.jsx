import { useEffect, useRef, useState, createContext, useContext } from "react";
import axios from "axios";
import { Landmark, LoaderCircle, Inbox } from "lucide-react";
import { Link } from "react-router-dom";
export const api = axios.create({ baseURL: "/api", timeout: 100000 });
api.interceptors.request.use((config) => {
  const token = sessionStorage.getItem("token");
  if (token && !config.headers.Authorization)
    config.headers.Authorization = "Bearer " + token;
  return config;
});
api.interceptors.response.use(
  (r) => r,
  (e) => {
    if (
      e.response?.status === 401 &&
      e.config?.url !== "/auth/login" &&
      sessionStorage.getItem("token")
    ) {
      sessionStorage.removeItem("token");
      window.location.assign("/login");
    }
    return Promise.reject(e);
  },
);
export const Context = createContext(null);
export const useSession = () => useContext(Context);
export const cats = [
  "Electrical",
  "Plumbing",
  "Wi-Fi and Network",
  "Laboratory Equipment",
  "Classroom Infrastructure",
  "Cleaning and Sanitation",
  "Furniture",
  "Hostel Maintenance",
  "Other",
];
export const priorities = ["Low", "Medium", "High", "Critical"];
export const statuses = [
  "Submitted",
  "Under Review",
  "Assigned",
  "Appointment Proposed",
  "Scheduled",
  "In Progress",
  "Awaiting Student Confirmation",
  "Awaiting Admin Closure",
  "Reopened",
  "Resolved",
  "Closed",
];
export const date = (v) =>
  v
    ? new Date(v + "Z").toLocaleDateString(undefined, {
        month: "short",
        day: "numeric",
        year: "numeric",
      })
    : "—";
export function message(e) {
  const d = e.response?.data?.detail;
  return Array.isArray(d)
    ? d.map((x) => x.msg).join(". ")
    : d || "Could not complete the request. Please try again.";
}
export function useLoad(path) {
  const [state, set] = useState({}),
    [version, refresh] = useState(0);
  useEffect(() => {
    let live = true;
    set({});
    if (path)
      api
        .get(path)
        .then((r) => live && set({ data: r.data }))
        .catch((e) => live && set({ error: message(e) }));
    return () => {
      live = false;
    };
  }, [path, version]);
  return { ...state, reload: () => refresh((n) => n + 1) };
}
export function State({ data, error, children }) {
  if (error)
    return (
      <p role="alert" className="warn">
        {error}
      </p>
    );
  if (data == null)
    return (
      <p role="status" className="muted flex gap-2">
        <LoaderCircle className="spin" />
        Loading…
      </p>
    );
  return children;
}
export function Empty({ children }) {
  return (
    <div className="empty">
      <Inbox size={27} />
      <p>{children}</p>
    </div>
  );
}
export function Brand() {
  return (
    <Link className="brand" to="/">
      <span className="brandmark">
        <Landmark size={24} />
      </span>
      Campus<span className="brandlight">Works</span>
    </Link>
  );
}
export function Badge({ value }) {
  return (
    <span className={"badge " + value.toLowerCase().replaceAll(" ", "-")}>
      {value}
    </span>
  );
}
export function Field({ label, children }) {
  return (
    <label className="field">
      <span>{label}</span>
      {children}
    </label>
  );
}
export function Select({ items, ...props }) {
  return (
    <select {...props}>
      {items.map((x) => (
        <option key={x}>{x}</option>
      ))}
    </select>
  );
}
export function Head({ eyebrow, title, children }) {
  return (
    <header className="pagehead">
      <div>
        <small>{eyebrow}</small>
        <h1>{title}</h1>
      </div>
      {children}
    </header>
  );
}
export function useAction() {
  const { toast } = useSession();
  const [busy, set] = useState(false);
  return [
    busy,
    async (fn, success) => {
      set(true);
      try {
        await fn();
        if (success) toast(success);
        return true;
      } catch (e) {
        toast(message(e));
        return false;
      } finally {
        set(false);
      }
    },
  ];
}

export function Modal({ label, onClose, children }) {
  const ref = useRef(null);
  useEffect(() => {
    const dialog = ref.current;
    dialog.showModal();
    return () => dialog.close();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-label={label}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
    >
      {children}
    </dialog>
  );
}
