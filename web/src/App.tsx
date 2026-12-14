import { Navigate, Outlet, Route, Routes, useLocation } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { get } from "./lib/api";
import type { SetupState } from "./lib/types";
import { useAuth } from "./lib/auth";
import { TabBar } from "./components/TabBar";
import Login from "./routes/Login";
import { Forgot, Register, Reset } from "./routes/AuthPages";
import Onboarding from "./routes/Onboarding";
import Today from "./routes/Today";
import Plan from "./routes/Plan";
import Foods from "./routes/Foods";
import Settings from "./routes/Settings";
import Body from "./routes/Body";
import Training from "./routes/Training";

function Loading() {
  return (
    <div className="mx-auto max-w-[560px] px-4 pt-6 grid gap-3" aria-busy="true">
      <div className="skeleton" style={{ height: 28, width: 120 }} />
      <div className="skeleton" style={{ height: 110 }} />
      <div className="skeleton" style={{ height: 64 }} />
    </div>
  );
}

/** Só entra quem está autenticado. */
function AuthOnly() {
  const { user, ready } = useAuth();
  const loc = useLocation();
  if (!ready) return <Loading />;
  if (!user) return <Navigate to="/entrar" replace state={{ from: loc.pathname }} />;
  return <Outlet />;
}

/** O app propriamente dito: quem ainda não tem perfil, refeições e meta passa antes pela sessão inicial. */
function Shell() {
  const setup = useQuery({ queryKey: ["setup"], queryFn: () => get<SetupState>("/setup") });
  if (setup.isPending) return <Loading />;
  if (setup.data && !setup.data.done) return <Navigate to="/comecar" replace />;
  return (
    <>
      <Outlet />
      <TabBar />
    </>
  );
}

export default function App() {
  return (
    <Routes>
      <Route path="/entrar" element={<Login />} />
      <Route path="/criar-conta" element={<Register />} />
      <Route path="/esqueci" element={<Forgot />} />
      <Route path="/redefinir" element={<Reset />} />
      <Route element={<AuthOnly />}>
        <Route path="/comecar" element={<Onboarding />} />
        <Route element={<Shell />}>
          <Route index element={<Today />} />
          <Route path="/plano" element={<Plan />} />
          <Route path="/alimentos" element={<Foods />} />
          <Route path="/ajustes" element={<Settings />} />
          <Route path="/treino" element={<Training />} />
          <Route path="/corpo" element={<Body />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Route>
    </Routes>
  );
}
