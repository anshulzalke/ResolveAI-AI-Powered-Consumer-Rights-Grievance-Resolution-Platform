import { Link, useNavigate } from "react-router-dom";
import { LogOut, Plus, Scale } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { LANGUAGE_LABELS } from "../utils/format";

export function Navbar() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate("/login", { replace: true });
  };

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur">
      <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3 sm:px-6 lg:px-8">
        <Link to="/dashboard" className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-white shadow-sm">
            <Scale className="h-5 w-5" />
          </div>
          <div>
            <span className="text-lg font-bold tracking-tight text-slate-900">
              ResolveAI
            </span>
            <span className="hidden text-xs text-slate-500 sm:block">
              Indian Consumer Rights &amp; Grievance Assistant
            </span>
          </div>
        </Link>

        <div className="flex items-center gap-3">
          {user && (
            <span
              title="Preferred Language"
              className="hidden rounded-full border border-indigo-200 bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-700 sm:inline-flex"
            >
              {LANGUAGE_LABELS[user.preferredLanguage] ?? user.preferredLanguage}
            </span>
          )}

          <Link
            to="/cases/new"
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700"
          >
            <Plus className="h-4 w-4" />
            <span>New Grievance</span>
          </Link>

          <button
            type="button"
            onClick={handleLogout}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm font-medium text-slate-700 transition hover:bg-slate-50"
          >
            <LogOut className="h-4 w-4" />
            <span className="hidden sm:inline">Logout</span>
          </button>
        </div>
      </div>
    </header>
  );
}
