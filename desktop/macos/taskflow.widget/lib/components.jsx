import { React } from "uebersicht";
import { sheet, head, primary, quiet, check } from "./theme.js";
import { ctl } from "./ctl.js";

const { useState, useEffect } = React;
const LANG_KEY = "taskflow-lang";

export const T = {
  th: { offline: "ออฟไลน์ · ข้อมูลล่าสุด", signIn: "เข้าสู่ระบบ", signInHint: "ใช้บัญชีเดียวกับเว็บ TaskFlow",
    missing: "ยังไม่ได้ติดตั้ง companion ของ TaskFlow", missingHint: "รันตัวติดตั้งของ Mac อีกครั้ง",
    refresh: "รีเฟรช", web: "เปิดเว็บ", signOut: "ออกจากระบบ", lang: "EN", failed: "ทำไม่สำเร็จ ลองอีกครั้ง",
    synced: "อัปเดต" },
  en: { offline: "Offline · last saved data", signIn: "Sign in", signInHint: "Use your TaskFlow web account",
    missing: "The TaskFlow companion isn't running", missingHint: "Run the Mac installer again",
    refresh: "Refresh", web: "Open web", signOut: "Sign out", lang: "ไทย", failed: "That didn't work, try again",
    synced: "Updated" },
};

// Language is shared by all three widgets (same Übersicht origin).
export function useLang() {
  const [lang, setLang] = useState(() => localStorage.getItem(LANG_KEY) || "th");
  useEffect(() => {
    const onStorage = (e) => e.key === LANG_KEY && setLang(e.newValue || "th");
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);
  const toggle = () => { const next = lang === "th" ? "en" : "th"; localStorage.setItem(LANG_KEY, next); setLang(next); };
  return [lang, toggle];
}

export function useNow(ms = 1000) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => { const id = setInterval(() => setNow(Date.now()), ms); return () => clearInterval(id); }, [ms]);
  return now;
}

// Wraps a widget body with the shared sheet, header and the companion/sign-in/offline states.
export function Frame({ title, result, lang, toggleLang, width, children, extraTools, onResult }) {
  const t = T[lang];
  const [busy, setBusy] = useState(false);
  const act = async (...args) => {
    setBusy(true);
    const r = await ctl(...args);
    setBusy(false);
    if (r.state && onResult) onResult(r);
  };
  const state = result && result.state;
  let body;
  if (!result) body = <p className={quiet}>…</p>;
  else if (!state) {
    body = (<div><p style={{ margin: "4px 0" }}>{t.missing}</p><p className={quiet}>{t.missingHint}</p></div>);
  } else if (!state.signedIn) {
    body = (
      <div style={{ padding: "6px 0" }}>
        <p className={quiet} style={{ marginTop: 0 }}>{t.signInHint}</p>
        <button className={primary} disabled={busy} onClick={() => act("login")}>{t.signIn}</button>
      </div>
    );
  } else body = children(state);
  return (
    <div className={sheet} style={{ width }}>
      <header className={head}>
        <h1>{title}</h1>
        <div className="tools">
          {extraTools}
          {state && state.signedIn && <button aria-label={t.refresh} title={t.refresh} onClick={() => act("refresh")}>↻</button>}
          {state && state.webUrl && <button aria-label={t.web} title={t.web} onClick={() => act("open-web")}>↗</button>}
          <button aria-label={t.lang} onClick={toggleLang}>{t.lang}</button>
        </div>
      </header>
      {state && state.signedIn && !state.online && (
        <p className={quiet} role="status" style={{ margin: "0 0 6px", color: "var(--WARM_INK)" }}>{t.offline}</p>
      )}
      {body}
    </div>
  );
}

export function Check({ checked, disabled, label, onClick }) {
  return (
    <button className={check} role="checkbox" aria-checked={checked} aria-label={label} disabled={disabled} onClick={onClick}>
      {checked && <svg width="11" height="11" viewBox="0 0 12 12" aria-hidden="true"><path d="M2 6.5 5 9l5-6" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /></svg>}
    </button>
  );
}
