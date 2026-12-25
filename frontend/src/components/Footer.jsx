import React from 'react';
import { Link } from 'react-router-dom';
import { PlaneTakeoff } from 'lucide-react';

export default function Footer() {
  return (
    <footer className="bg-primary-navy text-on-primary-navy">
      <div className="max-w-[1280px] mx-auto px-6 py-10 flex flex-col sm:flex-row items-center justify-between gap-4 text-xs text-primary-90">
        <div className="flex items-center gap-2">
          <PlaneTakeoff className="w-[18px] h-[18px] text-sky-300" />
          <span className="font-headline font-semibold tracking-wider uppercase text-white">
            AeroWay
          </span>
          <span>· © 2026 AeroWay Airlines Platform</span>
        </div>
        <div className="flex items-center gap-6">
          <Link to="/flights" className="hover:text-white transition-colors">
            Flights
          </Link>
          <Link to="/manage" className="hover:text-white transition-colors">
            Manage Booking
          </Link>
          <Link to="/dashboard" className="hover:text-white transition-colors">
            Dashboard
          </Link>
        </div>
      </div>
    </footer>
  );
}
