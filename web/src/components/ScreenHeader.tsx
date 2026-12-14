/** O cabeçalho coral de barriga arredondada, comum a todas as telas. */
import type { ReactNode } from "react";
import { useAuth } from "../lib/auth";
import { PersonMenu } from "./PersonMenu";
import { IconChevronLeft, IconChevronRight } from "../lib/icons";

export function ScreenHeader({
  title,
  sub,
  onPrev,
  onNext,
  nextDisabled,
  children,
}: {
  title: string;
  sub?: string;
  onPrev?: () => void;
  onNext?: () => void;
  nextDisabled?: boolean;
  children?: ReactNode;
}) {
  const { user, logout } = useAuth();
  return (
    <header className="topbar">
      <div className="mx-auto flex items-center gap-2" style={{ maxWidth: 560 }}>
        {onPrev && (
          <button className="topbar-btn" onClick={onPrev} aria-label="dia anterior">
            <IconChevronLeft size={20} />
          </button>
        )}
        <div className="min-w-0 flex-1" style={{ textAlign: onPrev ? "center" : "left" }}>
          <h1 className="topbar-title truncate">{title}</h1>
          {sub && <p className="topbar-sub truncate">{sub}</p>}
        </div>
        {onNext && (
          <button className="topbar-btn" onClick={onNext} disabled={nextDisabled} aria-label="dia seguinte">
            <IconChevronRight size={20} />
          </button>
        )}
        <PersonMenu user={user} onLogout={logout} />
      </div>
      {children && (
        <div className="mx-auto" style={{ maxWidth: 560 }}>
          {children}
        </div>
      )}
    </header>
  );
}
