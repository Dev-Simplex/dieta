/** Telas públicas de conta: criar conta, esqueci minha senha e redefinir. Herdam o visual do Login. */
import { useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { post } from "../lib/api";
import { useAuth } from "../lib/auth";

export function AuthShell({ title, lead, children }: { title: string; lead: string; children: ReactNode }) {
  return (
    <main className="mx-auto px-5" style={{ maxWidth: 420, paddingTop: "10vh" }}>
      <div className="grid gap-2 pb-7 enter">
        <div className="flex gap-2" aria-hidden="true">
          <span style={{ width: 13, height: 13, borderRadius: 999, background: "var(--carb)" }} />
          <span style={{ width: 13, height: 13, borderRadius: 999, background: "var(--protein)" }} />
          <span style={{ width: 13, height: 13, borderRadius: 999, background: "var(--fat)" }} />
        </div>
        <h1 style={{ fontSize: 34, fontWeight: 800, letterSpacing: "-0.02em", lineHeight: 1.1 }}>{title}</h1>
        <p style={{ color: "var(--ink-2)", fontWeight: 600 }}>{lead}</p>
      </div>
      {children}
    </main>
  );
}

export function Erro({ children }: { children: ReactNode }) {
  return (
    <p role="alert" style={{ color: "var(--over)", fontWeight: 600 }}>
      {children}
    </p>
  );
}

export function AuthLink({ to, children }: { to: string; children: ReactNode }) {
  return (
    <Link to={to} style={{ color: "var(--brand)", fontWeight: 700 }}>
      {children}
    </Link>
  );
}

export function Register() {
  const { register } = useAuth();
  const nav = useNavigate();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await register(name.trim(), email.trim(), password);
      // conta nova ainda não tem perfil nem meta: a sessão inicial cuida do resto
      nav("/comecar", { replace: true });
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell title="Criar conta" lead="Leva um minuto. Depois você monta a sua meta e as suas refeições.">
      <form onSubmit={submit} className="card card-pad grid gap-4 enter">
        <label className="grid gap-1.5">
          <span className="fld-label">Nome</span>
          <input className="field" autoComplete="name" required maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        <label className="grid gap-1.5">
          <span className="fld-label">E-mail</span>
          <input className="field" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label className="grid gap-1.5">
          <span className="fld-label">Senha</span>
          <input className="field" type="password" autoComplete="new-password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} />
          <span style={{ fontSize: 12.5, fontWeight: 600, color: "var(--ink-3)" }}>pelo menos 8 caracteres</span>
        </label>
        {error && <Erro>{error}</Erro>}
        <button className="btn btn-primary" style={{ minHeight: 50 }} disabled={busy}>
          {busy ? "Criando…" : "Criar conta"}
        </button>
      </form>
      <p className="pt-4 text-center" style={{ fontSize: 14, color: "var(--ink-3)", fontWeight: 600 }}>
        Já tem conta? <AuthLink to="/entrar">Entrar</AuthLink>
      </p>
    </AuthShell>
  );
}

export function Forgot() {
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await post("/auth/forgot", { email: email.trim() });
      setSent(true);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell title="Esqueci minha senha" lead="Diga o e-mail da conta e mandamos um link para criar uma senha nova.">
      {sent ? (
        <div className="card card-pad grid gap-3 enter" role="status">
          <p style={{ fontWeight: 700 }}>Pedido enviado.</p>
          <p style={{ color: "var(--ink-2)", fontWeight: 600 }}>
            Se existir uma conta com esse e-mail, o link chega em instantes e vale por 30 minutos. Olhe também o spam.
          </p>
        </div>
      ) : (
        <form onSubmit={submit} className="card card-pad grid gap-4 enter">
          <label className="grid gap-1.5">
            <span className="fld-label">E-mail</span>
            <input className="field" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </label>
          {error && <Erro>{error}</Erro>}
          <button className="btn btn-primary" style={{ minHeight: 50 }} disabled={busy}>
            {busy ? "Enviando…" : "Enviar o link"}
          </button>
        </form>
      )}
      <p className="pt-4 text-center" style={{ fontSize: 14, color: "var(--ink-3)", fontWeight: 600 }}>
        <AuthLink to="/entrar">Voltar para entrar</AuthLink>
      </p>
    </AuthShell>
  );
}

export function Reset() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const [password, setPassword] = useState("");
  const [again, setAgain] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const differ = again.length > 0 && password !== again;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await post("/auth/reset", { token, new_password: password });
      setDone(true);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (!token) {
    return (
      <AuthShell title="Link incompleto" lead="Abra o link direto do e-mail, ou peça um novo.">
        <p className="text-center">
          <AuthLink to="/esqueci">Pedir um novo link</AuthLink>
        </p>
      </AuthShell>
    );
  }

  return (
    <AuthShell title="Senha nova" lead="Escolha uma senha com pelo menos 8 caracteres.">
      {done ? (
        <div className="card card-pad grid gap-3 enter" role="status">
          <p style={{ fontWeight: 700 }}>Senha trocada.</p>
          <p style={{ color: "var(--ink-2)", fontWeight: 600 }}>Quem estava com a conta aberta em outro aparelho precisa entrar de novo.</p>
          <Link className="btn btn-primary" style={{ minHeight: 50 }} to="/entrar">
            Entrar
          </Link>
        </div>
      ) : (
        <form onSubmit={submit} className="card card-pad grid gap-4 enter">
          <label className="grid gap-1.5">
            <span className="fld-label">Senha nova</span>
            <input className="field" type="password" autoComplete="new-password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} />
          </label>
          <label className="grid gap-1.5">
            <span className="fld-label">Repita a senha</span>
            <input className="field" type="password" autoComplete="new-password" required value={again} onChange={(e) => setAgain(e.target.value)} />
            {differ && <span style={{ fontSize: 12.5, fontWeight: 600, color: "var(--over)" }}>as duas não batem</span>}
          </label>
          {error && <Erro>{error}</Erro>}
          <button className="btn btn-primary" style={{ minHeight: 50 }} disabled={busy || differ || password.length < 8}>
            {busy ? "Salvando…" : "Trocar a senha"}
          </button>
          {error && <AuthLink to="/esqueci">Pedir um novo link</AuthLink>}
        </form>
      )}
    </AuthShell>
  );
}
