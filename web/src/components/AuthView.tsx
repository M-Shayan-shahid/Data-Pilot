"use client";

import { useState } from "react";
import {
  ArrowRight,
  BarChart3,
  Eye,
  EyeOff,
  Loader2,
  Lock,
  Mail,
  Radar,
  ShieldCheck,
  Sparkles,
  UserRound,
  Wand2,
} from "lucide-react";
import { api } from "@/lib/api";
import { saveSession } from "@/lib/auth";
import type { AuthUser } from "@/lib/types";

type Mode = "login" | "signup";

const FEATURES = [
  { icon: Sparkles, title: "Ask in plain English", text: "Specialist agents answer revenue, profit and comparison questions." },
  { icon: BarChart3, title: "Automatic dashboards", text: "Charts are generated from each dataset and saved as snapshots." },
  { icon: Wand2, title: "Safe cleaning", text: "Preview every fix and keep the original file untouched." },
];

export function AuthView({ onAuthenticated }: { onAuthenticated: (user: AuthUser) => void }) {
  const [mode, setMode] = useState<Mode>("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  function switchMode(next: Mode) {
    if (busy || next === mode) return;
    setMode(next);
    setError("");
    setPassword("");
    setConfirm("");
  }

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setError("");

    const cleanEmail = email.trim();
    if (!cleanEmail) {
      setError("Enter your email address.");
      return;
    }
    if (!password) {
      setError("Enter your password.");
      return;
    }
    if (mode === "signup") {
      if (password.length < 8) {
        setError("Use at least 8 characters for your password.");
        return;
      }
      if (password !== confirm) {
        setError("The two passwords do not match.");
        return;
      }
    }

    setBusy(true);
    try {
      const result =
        mode === "login"
          ? await api.login(cleanEmail, password)
          : await api.signup(cleanEmail, name.trim(), password);
      saveSession(result.token, result.user);
      onAuthenticated(result.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="relative z-[1] min-h-screen px-4 py-8 text-mist sm:px-6 lg:flex lg:items-center lg:justify-center lg:py-10">
      <div className="mx-auto grid w-full max-w-5xl overflow-hidden rounded-[26px] border border-lineSoft bg-surface shadow-[0_35px_90px_-45px_rgba(25,24,37,0.45)] lg:grid-cols-[1.05fr_1fr]">
        {/* Brand / pitch */}
        <section className="relative hidden flex-col justify-between overflow-hidden bg-[#191825] p-10 text-white lg:flex">
          <div className="pointer-events-none absolute -left-20 -top-24 h-72 w-72 rounded-full bg-accent/25 blur-3xl" />
          <div className="pointer-events-none absolute -bottom-24 -right-16 h-72 w-72 rounded-full bg-plum/25 blur-3xl" />

          <div className="relative">
            <div className="flex items-center gap-3">
              <span className="flex h-11 w-11 items-center justify-center rounded-[14px] bg-accent-gradient shadow-glow">
                <Radar size={21} strokeWidth={2.1} />
              </span>
              <div>
                <p className="text-xl font-bold leading-none tracking-tight">Data Pilot</p>
                <p className="mt-1 text-[10.5px] font-semibold uppercase tracking-[0.16em] text-white/55">
                  Analytics workspace
                </p>
              </div>
            </div>

            <h1 className="mt-12 max-w-sm text-[2.1rem] font-bold leading-[1.15] tracking-tight">
              Your data, your questions, your private workspace.
            </h1>
            <p className="mt-4 max-w-sm text-sm leading-6 text-white/65">
              Sign in to keep every dataset, conversation and dashboard tied to your own
              account. Nothing is shared with other users.
            </p>
          </div>

          <div className="relative mt-12 space-y-4">
            {FEATURES.map(({ icon: Icon, title, text }) => (
              <div key={title} className="flex items-start gap-3">
                <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-white/10 text-white/85 ring-1 ring-white/10">
                  <Icon size={15} />
                </span>
                <div>
                  <p className="text-sm font-semibold text-white/90">{title}</p>
                  <p className="mt-0.5 text-xs leading-5 text-white/55">{text}</p>
                </div>
              </div>
            ))}
          </div>

          <p className="relative mt-10 flex items-center gap-2 text-[11px] font-medium text-white/45">
            <ShieldCheck size={13} /> Passwords are salted and hashed; sessions expire automatically.
          </p>
        </section>

        {/* Form */}
        <section className="bg-surface p-6 sm:p-9 lg:p-10">
          <div className="mb-7 flex items-center gap-3 lg:hidden">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-accent-gradient text-white shadow-glow">
              <Radar size={19} />
            </span>
            <div>
              <p className="text-lg font-bold leading-none tracking-tight">Data Pilot</p>
              <p className="mt-1 text-[10px] font-semibold uppercase tracking-[0.16em] text-muted">
                Analytics workspace
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 rounded-xl border border-lineSoft bg-panel/60 p-1">
            <button
              type="button"
              onClick={() => switchMode("login")}
              aria-pressed={mode === "login"}
              className={`flex-1 rounded-lg px-3 py-2 text-sm font-semibold transition ${
                mode === "login" ? "bg-surface text-mist shadow-sm ring-1 ring-lineSoft" : "text-muted hover:text-mist"
              }`}
            >
              Sign in
            </button>
            <button
              type="button"
              onClick={() => switchMode("signup")}
              aria-pressed={mode === "signup"}
              className={`flex-1 rounded-lg px-3 py-2 text-sm font-semibold transition ${
                mode === "signup" ? "bg-surface text-mist shadow-sm ring-1 ring-lineSoft" : "text-muted hover:text-mist"
              }`}
            >
              Create account
            </button>
          </div>

          <h2 className="mt-7 text-2xl font-bold leading-tight tracking-tight">
            {mode === "login" ? "Welcome back" : "Start your workspace"}
          </h2>
          <p className="mt-1.5 text-sm text-muted">
            {mode === "login"
              ? "Sign in to reopen your datasets and conversations."
              : "Create an account to keep your uploads separate and private."}
          </p>

          <form className="mt-6 space-y-4" onSubmit={submit} noValidate>
            {mode === "signup" && (
              <label className="block">
                <span className="label">Name</span>
                <span className="relative mt-1.5 block">
                  <UserRound size={15} className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-[#9A9AA8]" />
                  <input
                    className="input pl-10"
                    type="text"
                    name="name"
                    autoComplete="name"
                    placeholder="Alex Morgan"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    maxLength={60}
                    disabled={busy}
                  />
                </span>
              </label>
            )}

            <label className="block">
              <span className="label">Email</span>
              <span className="relative mt-1.5 block">
                <Mail size={15} className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-[#9A9AA8]" />
                <input
                  className="input pl-10"
                  type="email"
                  name="email"
                  autoComplete="email"
                  placeholder="you@example.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  aria-invalid={Boolean(error)}
                  disabled={busy}
                  required
                />
              </span>
            </label>

            <label className="block">
              <span className="label">Password</span>
              <span className="relative mt-1.5 block">
                <Lock size={15} className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-[#9A9AA8]" />
                <input
                  className="input px-10"
                  type={showPassword ? "text" : "password"}
                  name="password"
                  autoComplete={mode === "login" ? "current-password" : "new-password"}
                  placeholder={mode === "login" ? "Your password" : "At least 8 characters"}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  aria-invalid={Boolean(error)}
                  disabled={busy}
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((value) => !value)}
                  className="absolute right-2 top-1/2 flex h-8 w-8 -translate-y-1/2 items-center justify-center rounded-lg text-[#9A9AA8] transition hover:bg-panel hover:text-mist focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/40"
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  tabIndex={0}
                >
                  {showPassword ? <EyeOff size={15} /> : <Eye size={15} />}
                </button>
              </span>
            </label>

            {mode === "signup" && (
              <label className="block">
                <span className="label">Confirm password</span>
                <span className="relative mt-1.5 block">
                  <Lock size={15} className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-[#9A9AA8]" />
                  <input
                    className="input pl-10"
                    type={showPassword ? "text" : "password"}
                    name="confirm-password"
                    autoComplete="new-password"
                    placeholder="Repeat your password"
                    value={confirm}
                    onChange={(e) => setConfirm(e.target.value)}
                    aria-invalid={Boolean(error)}
                    disabled={busy}
                    required
                  />
                </span>
              </label>
            )}

            <div aria-live="polite" role="alert" className={error ? "block" : "hidden"}>
              {error && (
                <p className="rounded-xl border border-danger/25 bg-danger/[0.06] px-3.5 py-2.5 text-sm text-danger">
                  {error}
                </p>
              )}
            </div>

            <button type="submit" className="btn-primary w-full justify-center py-2.5" disabled={busy}>
              {busy ? (
                <>
                  <Loader2 size={16} className="animate-spin" />
                  {mode === "login" ? "Signing in…" : "Creating account…"}
                </>
              ) : (
                <>
                  {mode === "login" ? "Sign in" : "Create account"}
                  <ArrowRight size={16} />
                </>
              )}
            </button>
          </form>

          <p className="mt-6 text-center text-xs leading-5 text-muted">
            {mode === "login" ? "New to Data Pilot? " : "Already have an account? "}
            <button
              type="button"
              onClick={() => switchMode(mode === "login" ? "signup" : "login")}
              className="font-semibold text-accent transition hover:text-accentSoft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/40"
            >
              {mode === "login" ? "Create an account" : "Sign in instead"}
            </button>
          </p>
        </section>
      </div>
    </div>
  );
}
