import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  BrowserRouter,
  Routes,
  Route,
  Link,
  NavLink,
  Navigate,
  Outlet,
  useLocation,
  useNavigate,
  useParams,
} from "react-router-dom";
import {
  LayoutDashboard,
  Inbox,
  Plus,
  ChartColumn,
  UsersRound,
  LibraryBig,
  MessageCircle,
  Bell,
  UserCircle,
  LogOut,
  Menu,
  X,
  CheckCheck,
} from "lucide-react";
import { Context, useSession, api, Brand, Head } from "./shared";
import { Landing, Auth } from "./Public";
import { Listing, Dashboard, Detail, TicketForm } from "./Complaints";
import {
  Assistant,
  Users,
  Knowledge,
  Analytics,
  Profile,
  Notifications,
} from "./Workspace";
import "./style.css";
const routes = [
  ["dashboard", "Overview", LayoutDashboard],
  ["complaints", "Complaints", Inbox],
  ["submit", "Report an issue", Plus, ["student"]],
  ["completed", "Completed tasks", CheckCheck, ["staff"]],
  ["analytics", "Analytics", ChartColumn, ["admin"]],
  ["people", "People", UsersRound, ["admin"]],
  ["knowledge", "Knowledge base", LibraryBig, ["admin"]],
  [
    "assistant",
    "Campus assistant",
    MessageCircle,
    ["admin", "student", "staff"],
  ],
  ["notifications", "Notifications", Bell],
  ["profile", "My profile", UserCircle],
];
function RoleDashboard() {
  const { user } = useSession(),
    { role } = useParams();
  return role === user.role ? (
    <Dashboard />
  ) : (
    <Navigate to={"/" + user.role + "/dashboard"} replace />
  );
}
function Shell() {
  const { user, setUser } = useSession(),
    loc = useLocation(),
    nav = useNavigate();
  const [menu, set] = useState(false);
  useEffect(() => set(false), [loc.pathname]);
  if (!user) return <Navigate to="/login" replace />;
  const current = routes.find(([path]) => loc.pathname.split("/")[1] === path);
  if (current?.[3] && !current[3].includes(user.role))
    return <Navigate to="/dashboard" replace />;
  return (
    <div className="shell">
      <aside className={"sidebar " + (menu ? "opened" : "")}>
        <Brand />
        <small>
          {user.role === "admin" ? "ADMINISTRATOR" : user.role.toUpperCase()}{" "}
          WORKSPACE
        </small>
        <nav>
          {routes
            .filter((r) => !r[3] || r[3].includes(user.role))
            .map(([path, label, Icon]) => (
              <NavLink key={path} to={"/" + path}>
                <Icon size={18} />
                {label}
              </NavLink>
            ))}
        </nav>
        <button
          className="signout"
          onClick={() => {
            sessionStorage.removeItem("token");
            setUser(null);
            nav("/");
          }}
        >
          <LogOut size={17} />
          Sign out
        </button>
      </aside>
      <main className="workmain">
        <header className="topbar">
          <button
            className="mobiletoggle"
            aria-label="Toggle navigation"
            onClick={() => set(!menu)}
          >
            {menu ? <X /> : <Menu />}
          </button>
          <span>Campus operations</span>
          <Link aria-label="Notifications" to="/notifications">
            <Bell size={18} />
          </Link>
          <Link className="avatar" aria-label="Profile" to="/profile">
            {user.name[0]}
          </Link>
        </header>
        <div className="content">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
function App() {
  const [user, setUser] = useState(null),
    [ready, setReady] = useState(!sessionStorage.getItem("token")),
    [notice, toast] = useState("");
  useEffect(() => {
    if (sessionStorage.getItem("token"))
      api
        .get("/auth/me")
        .then((r) => setUser(r.data))
        .finally(() => setReady(true));
  }, []);
  useEffect(() => {
    if (notice) {
      const t = setTimeout(() => toast(""), 5000);
      return () => clearTimeout(t);
    }
  }, [notice]);
  return (
    <Context.Provider value={{ user, setUser, toast }}>
      {ready ? (
        <Routes>
          <Route path="/" element={<Landing />} />
          <Route path="/login" element={<Auth />} />
          <Route path="/register" element={<Auth register />} />
          <Route element={<Shell />}>
            <Route
              path="dashboard"
              element={
                <Navigate to={"/" + user?.role + "/dashboard"} replace />
              }
            />
            <Route path=":role/dashboard" element={<RoleDashboard />} />
            <Route path="complaints" element={<Listing />} />
            <Route path="complaints/:id" element={<Detail />} />
            <Route
              path="submit"
              element={
                <>
                  <Head eyebrow="SERVICE DESK" title="Report an issue" />
                  <TicketForm />
                </>
              }
            />
            <Route path="completed" element={<Listing completed />} />
            <Route path="assistant" element={<Assistant />} />
            <Route path="people" element={<Users />} />
            <Route path="knowledge" element={<Knowledge />} />
            <Route path="analytics" element={<Analytics />} />
            <Route path="notifications" element={<Notifications />} />
            <Route path="profile" element={<Profile />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      ) : (
        <p className="spaced">Loading workspace…</p>
      )}
      {notice && (
        <div role="status" className="toast">
          {notice}
          <button aria-label="Dismiss message" onClick={() => toast("")}>
            <X size={15} />
          </button>
        </div>
      )}
    </Context.Provider>
  );
}
createRoot(document.getElementById("root")).render(
  <BrowserRouter>
    <App />
  </BrowserRouter>,
);
