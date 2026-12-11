import {
  Link,
  useLocation,
  useNavigate,
  useSearchParams,
} from "react-router-dom";
import {
  ArrowRight,
  GraduationCap,
  Wrench,
  ShieldCheck,
  Landmark,
} from "lucide-react";
import { api, Brand, Field, Modal, useSession, useAction } from "./shared";

export function Landing() {
  const { hash } = useLocation();
  const navigate = useNavigate();
  const closeGuide = () => navigate("/", { replace: true });
  return (
    <div className="landing portal-home">
      <header className="publicnav">
        <span className="brand">
          <span className="brandmark">
            <Landmark size={24} aria-hidden="true" />
          </span>
          Campus<span className="brandlight">Works</span>
        </span>
        <nav aria-label="Homepage">
          <Link to="#how-it-works">How It Works</Link>
        </nav>
      </header>
      <main className="hero">
        <div className="herotext">
          <h1>
            Campus<em>Works</em>
          </h1>
          <div className="portal-choices">
            {[
              ["Student", GraduationCap],
              ["Staff", Wrench],
              ["Admin", ShieldCheck],
            ].map(([role, Icon]) => (
              <Link key={role} to={"/login?portal=" + role}>
                <span className="portal-symbol">
                  <Icon size={34} strokeWidth={1.6} aria-hidden="true" />
                </span>
                <span>{role} Portal</span>
              </Link>
            ))}
          </div>
        </div>
        <figure className="campusphoto">
          <img
            src="/campus.jpg"
            alt="Rows of bookshelves in the campus library"
          />
        </figure>
      </main>
      {hash === "#how-it-works" && (
        <Modal label="How It Works" onClose={closeGuide}>
          <div className="formpanel">
            <h2>How It Works</h2>
            <p>
              Choose your portal and sign in. Students can register and report
              issues. Staff manage their assigned repairs. The administrator
              reviews requests and assigns work.
            </p>
            <button onClick={closeGuide}>Close</button>
          </div>
        </Modal>
      )}
    </div>
  );
}
export function Auth({ register = false }) {
  const [params] = useSearchParams();
  const selected = params.get("portal")?.toLowerCase();
  const portal =
    !register && ["admin", "staff"].includes(selected) ? selected : "student";
  const { setUser } = useSession();
  const nav = useNavigate();
  const [busy, act] = useAction();
  return (
    <main className="authpage">
      <section className="authform">
        <Brand />
        <small>MAINTENANCE WORKSPACE</small>
        <h1>
          {register
            ? "Create your account"
            : portal[0].toUpperCase() + portal.slice(1) + " Portal"}
        </h1>
        {register && <p>Register for student maintenance services.</p>}
        <form
          aria-label={portal[0].toUpperCase() + portal.slice(1) + " Portal"}
          onSubmit={(e) => {
            e.preventDefault();
            const v = Object.fromEntries(new FormData(e.target));
            act(async () => {
              if (register) await api.post("/auth/register", v);
              const { data } = await api.post("/auth/login", {
                email: v.email,
                password: v.password,
                portal,
              });
              sessionStorage.setItem("token", data.access_token);
              setUser(data.user);
              nav("/" + data.user.role + "/dashboard");
            });
          }}
        >
          {register && (
            <Field label="Full name">
              <input name="name" required maxLength="160" autoComplete="name" />
            </Field>
          )}
          <Field label="Email address">
            <input
              name="email"
              required
              type={portal === "student" ? "email" : "text"}
              inputMode="email"
              autoComplete="username"
            />
          </Field>
          <Field label="Password">
            <input
              name="password"
              type="password"
              required
              minLength={register ? 10 : 1}
              maxLength={128}
              autoComplete={register ? "new-password" : "current-password"}
            />
          </Field>
          {register && <small>Use at least 10 characters.</small>}
          <button disabled={busy}>
            {register ? "Create student account" : "Login"}
            <ArrowRight size={16} />
          </button>
        </form>
        {portal === "student" && (
          <Link to={register ? "/login?portal=Student" : "/register"}>
            {register
              ? "Already registered? Sign in"
              : "New student? Create an account"}
          </Link>
        )}
      </section>
      <div className="authphoto" />
    </main>
  );
}
