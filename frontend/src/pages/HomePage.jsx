import React from 'react';
import { Link } from 'react-router-dom';
import { Lock, ReceiptText, Headset } from 'lucide-react';
import HeroSearch from '../components/HeroSearch';
import RouteGlobeSection from '../components/RouteGlobeSection';

export default function HomePage() {
  return (
    <div>
      <HeroSearch />
      <RouteGlobeSection />

      {/* Travel Offers */}
      <section className="max-w-[1280px] mx-auto px-6 py-14">
        <h2 className="font-headline text-[28px] font-bold text-primary-text mb-6">
          Travel Offers
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6 items-stretch">
          <article className="bg-primary-navy text-on-primary-navy rounded-xl p-8 flex flex-col justify-between gap-5">
            <div>
              <span className="inline-flex items-center px-3 py-1 rounded-full bg-primary-20 text-xs font-label font-semibold">
                Business Cabin
              </span>
              <h3 className="mt-3 font-headline text-[22px] font-semibold">
                Save 15% on Business Class
              </h3>
              <p className="mt-2 font-body text-sm text-primary-90">
                Priority boarding, 40 kg checked baggage, and lie-flat seating on Mumbai–London and
                Dubai–Singapore routes booked 14 days ahead.
              </p>
            </div>
            <div>
              <Link
                to="/flights?cabin=Business"
                className="inline-flex items-center px-4 py-2 rounded-lg bg-surface text-primary-navy text-sm font-label font-semibold hover:bg-secondary-blue transition"
              >
                View Business Fares
              </Link>
            </div>
          </article>

          <article className="bg-surface border border-border rounded-xl p-8 flex flex-col justify-between gap-5">
            <div>
              <span className="inline-flex items-center px-3 py-1 rounded-full bg-secondary-blue text-on-secondary-blue text-xs font-label font-semibold">
                Flexible Booking
              </span>
              <h3 className="mt-3 font-headline text-[22px] font-semibold text-primary-text">
                Zero Date-Change Fee on Flex Fares
              </h3>
              <p className="mt-2 font-body text-sm text-secondary-text">
                Modify your travel dates up to 24 hours before departure with instant fare-difference
                calculation and automated e-ticket reissue.
              </p>
            </div>
            <div>
              <Link
                to="/flights"
                className="inline-flex items-center px-4 py-2 rounded-lg bg-action-blue text-on-action-blue text-sm font-label font-semibold hover:bg-secondary-30 transition"
              >
                Explore Flex Rules
              </Link>
            </div>
          </article>
        </div>
      </section>

      {/* Why Choose AeroWay */}
      <section className="bg-surface border-t border-border">
        <div className="max-w-[1280px] mx-auto px-6 py-14">
          <div className="max-w-xl mb-8">
            <h2 className="font-headline text-[28px] font-bold text-primary-text">
              Why choose AeroWay?
            </h2>
            <p className="mt-1 font-body text-sm text-secondary-text">
              Built for predictable journeys from search to boarding gate.
            </p>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            <div className="bg-background border border-border rounded-xl p-6 flex flex-col gap-2">
              <span className="w-10 h-10 rounded-lg bg-secondary-blue text-action-blue flex items-center justify-center">
                <Lock className="w-5 h-5" />
              </span>
              <h3 className="font-title text-base font-semibold text-primary-text">
                Secure booking
              </h3>
              <p className="font-body text-sm text-on-surface-subtle">
                15-minute fare holds, encrypted checkout, and instant PNR verification.
              </p>
            </div>

            <div className="bg-background border border-border rounded-xl p-6 flex flex-col gap-2">
              <span className="w-10 h-10 rounded-lg bg-secondary-blue text-action-blue flex items-center justify-center">
                <ReceiptText className="w-5 h-5" />
              </span>
              <h3 className="font-title text-base font-semibold text-primary-text">
                Transparent pricing
              </h3>
              <p className="font-body text-sm text-on-surface-subtle">
                Clear base fares, taxes, baggage allowances, and refund rules upfront.
              </p>
            </div>

            <div className="bg-background border border-border rounded-xl p-6 flex flex-col gap-2">
              <span className="w-10 h-10 rounded-lg bg-secondary-blue text-action-blue flex items-center justify-center">
                <Headset className="w-5 h-5" />
              </span>
              <h3 className="font-title text-base font-semibold text-primary-text">
                Customer support
              </h3>
              <p className="font-body text-sm text-on-surface-subtle">
                Real-time flight alerts, online check-in, and 24/7 reservation assistance.
              </p>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
