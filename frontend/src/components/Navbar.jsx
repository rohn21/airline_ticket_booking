import React, { useState } from 'react';
import { Link, NavLink, useNavigate } from 'react-router-dom';
import { PlaneTakeoff, Menu, X, User, LogOut } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

export default function Navbar() {
  const { user, isAuthenticated, logout } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    setMobileOpen(false);
    navigate('/');
  };

  const navLinkClass = ({ isActive }) =>
    `font-label text-sm py-5 transition-colors ${
      isActive
        ? 'font-medium text-sky-300 border-b-2 border-sky-400'
        : 'text-slate-300 hover:text-white'
    }`;

  return (
    <header className="sticky top-0 z-40 border-b border-white/10 bg-[#071831]/90 backdrop-blur-md text-white">
      <div className="max-w-[1280px] mx-auto px-6 h-16 flex items-center justify-between gap-6">
        <Link to="/" className="flex items-center gap-2.5">
          <span className="w-9 h-9 rounded-lg border border-white/15 bg-white/10 text-sky-300 flex items-center justify-center">
            <PlaneTakeoff className="w-[18px] h-[18px]" />
          </span>
          <span className="font-headline text-[15px] font-semibold tracking-[0.2em] uppercase text-white">
            AeroWay
          </span>
        </Link>

        <nav aria-label="Main navigation" className="hidden md:flex items-center gap-7">
          <NavLink to="/flights" className={navLinkClass}>
            Flights
          </NavLink>
          <a
            href="/#route-globe"
            className="font-label text-sm text-slate-300 hover:text-white py-5 transition-colors"
          >
            Route Globe
          </a>
          <NavLink to="/manage" className={navLinkClass}>
            Manage Booking
          </NavLink>
          <NavLink to="/manage?tab=checkin" className="font-label text-sm text-slate-300 hover:text-white py-5 transition-colors">
            Online Check-in
          </NavLink>
        </nav>

        <div className="hidden md:flex items-center gap-3">
          {isAuthenticated ? (
            <>
              <Link
                to="/dashboard"
                className="inline-flex items-center gap-2 px-4 py-2 rounded-full text-xs font-label font-semibold text-sky-200 bg-white/10 border border-white/15 hover:bg-white/15 transition-colors"
              >
                <User className="w-3.5 h-3.5" />
                <span>{user?.first_name || user?.email || 'Dashboard'}</span>
              </Link>
              <button
                type="button"
                onClick={handleLogout}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-full text-xs font-label font-semibold text-slate-300 hover:bg-white/10 hover:text-white transition-colors"
              >
                <LogOut className="w-3.5 h-3.5" />
                <span>Sign Out</span>
              </button>
            </>
          ) : (
            <>
              <Link
                to="/login"
                className="inline-flex items-center px-4 py-2 rounded-full text-xs font-label font-semibold text-slate-200 hover:bg-white/10 transition-colors"
              >
                Sign In
              </Link>
              <Link
                to="/register"
                className="inline-flex items-center px-4 py-2 rounded-full bg-white text-[#071831] text-xs font-label font-semibold hover:bg-sky-100 transition-colors"
              >
                Create Account
              </Link>
            </>
          )}
        </div>

        <button
          type="button"
          aria-label="Toggle navigation menu"
          onClick={() => setMobileOpen((prev) => !prev)}
          className="md:hidden w-9 h-9 rounded-lg border border-white/15 bg-white/5 flex items-center justify-center text-slate-200"
        >
          {mobileOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
        </button>
      </div>

      {mobileOpen && (
        <div className="md:hidden border-t border-white/10 bg-[#071831] px-6 py-4 space-y-3">
          <div className="flex flex-col gap-2 text-sm">
            <Link to="/flights" onClick={() => setMobileOpen(false)} className="py-1.5 text-slate-200 hover:text-white">
              Flights
            </Link>
            <a href="/#route-globe" onClick={() => setMobileOpen(false)} className="py-1.5 text-slate-200 hover:text-white">
              Route Globe
            </a>
            <Link to="/manage" onClick={() => setMobileOpen(false)} className="py-1.5 text-slate-200 hover:text-white">
              Manage Booking &amp; Check-in
            </Link>
          </div>
          <div className="pt-3 border-t border-white/10 flex items-center gap-3">
            {isAuthenticated ? (
              <>
                <Link
                  to="/dashboard"
                  onClick={() => setMobileOpen(false)}
                  className="flex-1 text-center px-4 py-2 rounded-full bg-white/10 text-xs font-semibold text-white"
                >
                  Dashboard
                </Link>
                <button
                  type="button"
                  onClick={handleLogout}
                  className="px-4 py-2 rounded-full border border-white/15 text-xs font-semibold text-slate-200"
                >
                  Sign Out
                </button>
              </>
            ) : (
              <>
                <Link
                  to="/login"
                  onClick={() => setMobileOpen(false)}
                  className="flex-1 text-center px-4 py-2 rounded-full border border-white/15 text-xs font-semibold text-slate-200"
                >
                  Sign In
                </Link>
                <Link
                  to="/register"
                  onClick={() => setMobileOpen(false)}
                  className="flex-1 text-center px-4 py-2 rounded-full bg-white text-[#071831] text-xs font-semibold"
                >
                  Create Account
                </Link>
              </>
            )}
          </div>
        </div>
      )}
    </header>
  );
}
