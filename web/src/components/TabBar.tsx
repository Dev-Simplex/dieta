import { NavLink } from "react-router";
import { IconBody, IconFoods, IconPlan, IconToday, IconTraining } from "../lib/icons";

const TABS = [
  { to: "/", label: "Hoje", Icon: IconToday, end: true },
  { to: "/plano", label: "Plano", Icon: IconPlan },
  { to: "/alimentos", label: "Alimentos", Icon: IconFoods },
  { to: "/treino", label: "Treino", Icon: IconTraining },
  { to: "/corpo", label: "Corpo", Icon: IconBody },
];

export function TabBar() {
  return (
    <nav aria-label="Seções" className="tabbar">
      {/* a tela monta aqui a sua ação principal */}
      <div id="action-slot" className="action-slot" />
      <div className="mx-auto grid grid-cols-5" style={{ maxWidth: 560 }}>
        {TABS.map(({ to, label, Icon, end }) => (
          <NavLink key={to} to={to} end={end} className={({ isActive }) => `tab${isActive ? " is-on" : ""}`}>
            <Icon size={22} />
            <span>{label}</span>
            <span className="tab-dot" />
          </NavLink>
        ))}
      </div>
    </nav>
  );
}
