import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { get } from "../lib/api";
import { useAuth } from "../lib/auth";

export default function Login() {
  const { login } = useAuth();
  const nav = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [google, setGoogle] = useState(false);
  const [params] = useSearchParams();
  const erroGoogle = params.get("erro") === "google";

  // o botão só existe quando o servidor tem o cliente OAuth configurado
  useEffect(() => {
    get<{ google: boolean }>("/auth/config")
      .then((c) => setGoogle(c.google))
      .catch(() => setGoogle(false));
  }, []);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email.trim(), password);
      nav("/", { replace: true });
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto px-5" style={{ maxWidth: 420, paddingTop: "12vh" }}>
      <div className="grid gap-2 pb-7 enter">
        <div className="flex gap-2" aria-hidden="true">
          <span style={{ width: 13, height: 13, borderRadius: 999, background: "var(--carb)" }} />
          <span style={{ width: 13, height: 13, borderRadius: 999, background: "var(--protein)" }} />
          <span style={{ width: 13, height: 13, borderRadius: 999, background: "var(--fat)" }} />
        </div>
        <h1 style={{ fontSize: 34, fontWeight: 800, letterSpacing: "-0.02em", lineHeight: 1.1 }}>Dieta</h1>
        <p style={{ color: "var(--ink-2)", fontWeight: 600 }}>
          O que eu como agora, quanto ainda cabe hoje, e está funcionando?
        </p>
      </div>

      <form onSubmit={submit} className="card card-pad grid gap-4 enter">
        <label className="grid gap-1.5">
          <span className="fld-label">E-mail</span>
          <input
            className="field"
            type="email"
            autoComplete="username"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </label>
        <label className="grid gap-1.5">
          <span className="fld-label">Senha</span>
          <input
            className="field"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>
        {(error || erroGoogle) && (
          <p role="alert" style={{ color: "var(--over)", fontWeight: 600 }}>
            {error ?? "Não deu para entrar com o Google. Tente de novo, ou use o e-mail e a senha."}
          </p>
        )}
        <button className="btn btn-primary" style={{ minHeight: 50 }} disabled={busy}>
          {busy ? "Entrando…" : "Entrar"}
        </button>
        {google && (
          <a className="btn btn-ghost" style={{ minHeight: 50 }} href="/api/auth/google/start">
            <svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true">
              <path fill="#EA4335" d="M24 9.5c3.5 0 6.6 1.2 9.1 3.6l6.8-6.8C35.8 2.4 30.3 0 24 0 14.6 0 6.5 5.4 2.6 13.2l7.9 6.1C12.4 13.5 17.7 9.5 24 9.5z" />
              <path fill="#4285F4" d="M46.5 24.5c0-1.6-.1-3.1-.4-4.5H24v9h12.7c-.6 3-2.3 5.5-4.8 7.2l7.5 5.8c4.4-4.1 7.1-10.1 7.1-17.5z" />
              <path fill="#FBBC05" d="M10.5 28.7a14.5 14.5 0 0 1 0-9.4l-7.9-6.1a24 24 0 0 0 0 21.6l7.9-6.1z" />
              <path fill="#34A853" d="M24 48c6.5 0 11.9-2.1 15.9-5.8l-7.5-5.8c-2.1 1.4-4.9 2.3-8.4 2.3-6.3 0-11.6-4-13.5-9.8l-7.9 6.1C6.5 42.6 14.6 48 24 48z" />
            </svg>
            Continuar com Google
          </a>
        )}
      </form>

      <p className="pt-4 text-center" style={{ fontSize: 13, color: "var(--ink-3)", fontWeight: 600 }}>
        <Link to="/esqueci" style={{ color: "var(--brand)", fontWeight: 700 }}>
          Esqueci minha senha
        </Link>
        {" · "}
        <Link to="/criar-conta" style={{ color: "var(--brand)", fontWeight: 700 }}>
          Criar conta
        </Link>
      </p>
    </main>
  );
}
