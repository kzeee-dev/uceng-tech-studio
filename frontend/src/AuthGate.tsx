import { FormEvent, useEffect, useMemo, useState } from "react";
import App from "./App";

type Session = {
  access_token: string;
  refresh_token: string;
  expires_at?: number;
  token_type?: string;
  user?: { id: string; email?: string };
};

const env = (import.meta as any).env || {};
const supabaseUrl = String(env.VITE_SUPABASE_URL || "").replace(/\/$/, "");
const supabaseAnonKey = String(env.VITE_SUPABASE_ANON_KEY || "");

async function authRequest(path: string, body: Record<string, unknown>) {
  const response = await fetch(`${supabaseUrl}/auth/v1/${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", apikey: supabaseAnonKey },
    body: JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const message = data.msg || data.message || data.error_description || data.error || "Permintaan autentikasi gagal.";
    throw new Error(String(message));
  }
  return data;
}

function persistSession(session: Session | null) {
  if (session) localStorage.setItem("uceng.supabase.session", JSON.stringify(session));
  else localStorage.removeItem("uceng.supabase.session");
}

export default function AuthGate() {
  const [session, setSession] = useState<Session | null>(null);
  const [mode, setMode] = useState<"login" | "register" | "recover">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(true);
  const [ready, setReady] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const configured = useMemo(() => Boolean(supabaseUrl && supabaseAnonKey), []);

  function applySession(next: Session | null) {
    setSession(next);
    persistSession(next);
  }

  useEffect(() => {
    let active = true;
    async function restore() {
      if (!configured) { setBusy(false); return; }
      try {
        const raw = localStorage.getItem("uceng.supabase.session");
        if (!raw) return;
        const saved = JSON.parse(raw) as Session;
        if (!saved.refresh_token) return;
        const refreshed = await authRequest("token?grant_type=refresh_token", { refresh_token: saved.refresh_token });
        if (active && refreshed.access_token) {
          const next = { ...refreshed, expires_at: Math.floor(Date.now() / 1000) + Number(refreshed.expires_in || 3600) };
          applySession(next);
        }
      } catch {
        persistSession(null);
      } finally {
        if (active) setBusy(false);
      }
    }
    void restore();
    return () => { active = false; };
  }, [configured]);

  useEffect(() => {
    if (!session) { setReady(false); return; }
    const originalFetch = window.fetch.bind(window);
    let liveSession = session;
    const apiFetch: typeof window.fetch = async (input, init) => {
      const requestUrl = typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
      const isApi = requestUrl.startsWith("/api/") || requestUrl.startsWith(window.location.origin + "/api/");
      if (!isApi) return originalFetch(input, init);

      const send = (token: string) => {
        const headers = new Headers(init?.headers || (input instanceof Request ? input.headers : undefined));
        headers.set("Authorization", `Bearer ${token}`);
        return originalFetch(input, { ...init, headers });
      };

      let response = await send(liveSession.access_token);
      if (response.status === 401 && liveSession.refresh_token) {
        try {
          const refreshed = await authRequest("token?grant_type=refresh_token", { refresh_token: liveSession.refresh_token });
          liveSession = { ...refreshed, expires_at: Math.floor(Date.now() / 1000) + Number(refreshed.expires_in || 3600) };
          persistSession(liveSession);
          setSession(liveSession);
          response = await send(liveSession.access_token);
        } catch {
          applySession(null);
        }
      }
      return response;
    };
    window.fetch = apiFetch;
    setReady(true);
    return () => { window.fetch = originalFetch; };
  }, [session]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setMessage("");
    try {
      if (mode === "recover") {
        await authRequest("recover", { email: email.trim() });
        setMessage("Tautan pemulihan dikirim jika email terdaftar. Periksa kotak masuk dan folder spam.");
      } else if (mode === "register") {
        const data = await authRequest("signup", { email: email.trim(), password });
        if (data.access_token) {
          applySession({ ...data, expires_at: Math.floor(Date.now() / 1000) + Number(data.expires_in || 3600) });
        } else {
          setMessage("Pendaftaran diterima. Verifikasi email melalui tautan yang dikirim sebelum login.");
          setMode("login");
        }
      } else {
        const data = await authRequest("token?grant_type=password", { email: email.trim(), password });
        applySession({ ...data, expires_at: Math.floor(Date.now() / 1000) + Number(data.expires_in || 3600) });
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Autentikasi gagal.");
    } finally {
      setBusy(false);
    }
  }

  async function signOut() {
    const current = session;
    applySession(null);
    setPassword("");
    if (current?.access_token && configured) {
      try {
        await fetch(`${supabaseUrl}/auth/v1/logout`, {
          method: "POST",
          headers: { apikey: supabaseAnonKey, Authorization: `Bearer ${current.access_token}` },
        });
      } catch { /* Local session is already cleared. */ }
    }
  }

  if (busy) return <div className="auth-screen"><div className="auth-card"><b>UCENG TECH STUDIO</b><p>Memeriksa sesi akun...</p></div></div>;

  if (!session || !ready) {
    return <div className="auth-screen">
      <form className="auth-card" onSubmit={submit}>
        <div className="auth-brand"><span>✦</span><div><b>UCENG TECH</b><small>STUDIO · CREATOR WORKSPACE</small></div></div>
        <div className="auth-kicker">PRIVATE CREATOR WORKSPACE</div>
        <h1>{mode === "login" ? "Selamat datang kembali." : mode === "register" ? "Buat akun studio." : "Pulihkan akses akun."}</h1>
        <p className="auth-description">Satu akun untuk workspace pribadi. Draft, preset, media, dan produksi dipisahkan dari akun lain.</p>
        {!configured && <div className="auth-alert">Supabase belum dikonfigurasi. Tambahkan VITE_SUPABASE_URL dan VITE_SUPABASE_ANON_KEY pada environment frontend sebelum aplikasi dijalankan.</div>}
        <label>Email<input type="email" required autoComplete="email" value={email} onChange={e => setEmail(e.target.value)} placeholder="nama@email.com"/></label>
        {mode !== "recover" && <label>Password<input type="password" required minLength={8} autoComplete={mode === "login" ? "current-password" : "new-password"} value={password} onChange={e => setPassword(e.target.value)} placeholder="Minimal 8 karakter"/></label>}
        {error && <div className="auth-error">{error}</div>}
        {message && <div className="auth-message">{message}</div>}
        <button className="auth-submit" disabled={busy || !configured}>{busy ? "Memproses..." : mode === "login" ? "Masuk ke workspace" : mode === "register" ? "Buat akun" : "Kirim tautan pemulihan"}</button>
        <div className="auth-links">
          {mode === "login" ? <><button type="button" onClick={() => {setMode("register");setError("");setMessage("");}}>Daftar akun baru</button><button type="button" onClick={() => {setMode("recover");setError("");setMessage("");}}>Lupa password?</button></> : <button type="button" onClick={() => {setMode("login");setError("");setMessage("");}}>Kembali ke login</button>}
        </div>
        <small className="auth-footnote">Akses akun diverifikasi server. Jangan bagikan password atau tautan pemulihan kepada siapa pun.</small>
      </form>
    </div>;
  }

  return <><div className="auth-session-bar"><span>{session.user?.email || "Akun terhubung"}</span><button type="button" onClick={() => void signOut()}>Keluar</button></div><App/></>;
}
