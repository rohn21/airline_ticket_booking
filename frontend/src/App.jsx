import React from 'react';
import { Routes, Route } from 'react-router-dom';
import Navbar from './components/Navbar';
import Footer from './components/Footer';
import HomePage from './pages/HomePage';
import FlightsPage from './pages/FlightsPage';
import SeatSelectionPage from './pages/SeatSelectionPage';
import CheckoutPage from './pages/CheckoutPage';
import ManageBookingPage from './pages/ManageBookingPage';
import DashboardPage from './pages/DashboardPage';
import AuthPage from './pages/AuthPage';
import BoardingPassVerifyPage from './pages/BoardingPassVerifyPage';

export default function App() {
  return (
    <div className="min-h-screen flex flex-col bg-background text-on-background">
      <Navbar />
      <main className="flex-1">
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/flights" element={<FlightsPage />} />
          <Route path="/flights/:flightId/seats" element={<SeatSelectionPage />} />
          <Route path="/checkout/:bookingId" element={<CheckoutPage />} />
          <Route path="/manage" element={<ManageBookingPage />} />
          <Route path="/boarding-pass/:pnr" element={<BoardingPassVerifyPage />} />
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route path="/login" element={<AuthPage defaultMode="login" />} />
          <Route path="/register" element={<AuthPage defaultMode="register" />} />
        </Routes>
      </main>
      <Footer />
    </div>
  );
}
