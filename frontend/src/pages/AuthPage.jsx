import React, { useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { AlertCircle, PlaneTakeoff } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

export default function AuthPage({ defaultMode = 'login' }) {
  const [mode, setMode] = useState(defaultMode);
  const [email, setEmail] = useState('');
  const [firstName, setFirstName] = useState('');
  const [lastName, setLastName] = useState('');
  const [password, setPassword] = useState('');
  const [password2, setPassword2] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  const { login, register } = useAuth();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const nextPath = searchParams.get('next') || '/dashboard';

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError('');
    try {
      if (mode === 'login') {
        await login({ email, password });
      } else {
        await register({
          email,
          first_name: firstName,
          last_name: lastName,
          password1: password,
          password2,
        });
      }
      navigate(nextPath);
    } catch (err) {
      setError(err.message || 'Authentication failed.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-[75vh] flex items-center justify-center px-6 py-12">
      <div className="w-full max-w-md bg-surface border border-border rounded-2xl p-8 shadow-sm">
        <div className="flex items-center gap-2.5 mb-6">
          <span className="w-9 h-9 rounded-lg bg-primary-navy text-sky-300 flex items-center justify-center">
            <PlaneTakeoff className="w-5 h-5" />
          </span>
          <span className="font-headline font-bold tracking-[0.18em] uppercase text-primary-navy">
            AeroWay
          </span>
        </div>

        <div className="grid grid-cols-2 gap-1 p-1 rounded-xl bg-surface-subtle border border-border mb-6">
          <button
            type="button"
            onClick={() => {
              setMode('login');
              setError('');
            }}
            className={`py-2 rounded-lg text-xs font-semibold transition ${
              mode === 'login' ? 'bg-primary-navy text-white' : 'text-secondary-text'
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => {
              setMode('register');
              setError('');
            }}
            className={`py-2 rounded-lg text-xs font-semibold transition ${
              mode === 'register' ? 'bg-primary-navy text-white' : 'text-secondary-text'
            }`}
          >
            Create Account
          </button>
        </div>

        {error && (
          <div className="mb-4 rounded-xl bg-error-surface border border-error/25 p-3 text-xs text-error flex items-start gap-2">
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {mode === 'register' && (
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-secondary-text mb-1">
                  First Name
                </label>
                <input
                  required
                  type="text"
                  value={firstName}
                  onChange={(e) => setFirstName(e.target.value)}
                  className="w-full h-11 px-3.5 rounded-xl border border-border text-sm focus:outline-none focus:border-action-blue"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-secondary-text mb-1">
                  Last Name
                </label>
                <input
                  required
                  type="text"
                  value={lastName}
                  onChange={(e) => setLastName(e.target.value)}
                  className="w-full h-11 px-3.5 rounded-xl border border-border text-sm focus:outline-none focus:border-action-blue"
                />
              </div>
            </div>
          )}

          <div>
            <label className="block text-xs font-medium text-secondary-text mb-1">Email</label>
            <input
              required
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              className="w-full h-11 px-3.5 rounded-xl border border-border text-sm focus:outline-none focus:border-action-blue"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-secondary-text mb-1">Password</label>
            <input
              required
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full h-11 px-3.5 rounded-xl border border-border text-sm focus:outline-none focus:border-action-blue"
            />
          </div>

          {mode === 'register' && (
            <div>
              <label className="block text-xs font-medium text-secondary-text mb-1">
                Confirm Password
              </label>
              <input
                required
                type="password"
                value={password2}
                onChange={(e) => setPassword2(e.target.value)}
                className="w-full h-11 px-3.5 rounded-xl border border-border text-sm focus:outline-none focus:border-action-blue"
              />
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="w-full h-11 rounded-xl bg-action-blue text-white text-sm font-semibold hover:bg-secondary-30 transition disabled:opacity-60"
          >
            {submitting
              ? 'Please wait...'
              : mode === 'login'
              ? 'Sign In'
              : 'Create Account'}
          </button>
        </form>
      </div>
    </div>
  );
}
