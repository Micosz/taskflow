import { React } from "uebersicht";
import { sheet, head, ruled, primary, quiet, check } from "./theme.js";
import { ctl } from "./ctl.js";

const { useState, useEffect } = React;
const LANG_KEY = "taskflow-lang";

export const T = {
  th: { offline: "ออฟไลน์ แสดงข้อมูลล่าสุด", signIn: "เข้าสู่ระบบ", signInHint: "ใช้บัญชีเดียวกับเว็บ TaskFlow",
    missing: "ยังไม่ได้ติดตั้ง companion ของ TaskFlow", missingHint: "รันตัวติดตั้งของ Mac อีกครั้ง",
    refresh: "รีเฟรช", web: "เปิดเว็บ", signOut: "ออกจากระบบ", lang: "EN", more: (n) => `อีก ${n} รายการ`, failed: "ทำไม่สำเร็จ ลองอีกครั้ง",
    synced: "อัปเดต" },
  en: { offline: "Offline, showing last saved data", signIn: "Sign in", signInHint: "Use your TaskFlow web account",
    missing: "The TaskFlow companion isn't running", missingHint: "Run the Mac installer again",
    refresh: "Refresh", web: "Open web", signOut: "Sign out", lang: "ไทย", more: (n) => `${n} more`, failed: "That didn't work, try again",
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

// Lucide-style line icons, one size and stroke everywhere.
const ICONS = {
  refresh: <><path d="M21 12a9 9 0 1 1-9-9c2.52 0 4.93 1 6.74 2.74L21 8" /><path d="M21 3v5h-5" /></>,
  web: <><path d="M7 7h10v10" /><path d="M7 17 17 7" /></>,
  prev: <path d="m15 18-6-6 6-6" />,
  next: <path d="m9 18 6-6-6-6" />,
  plus: <><path d="M5 12h14" /><path d="M12 5v14" /></>,
};
export function Icon({ name }) {
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{ICONS[name]}</svg>
  );
}

// Wraps a widget body with the shared sheet, header and the companion/sign-in/offline states.
// Refresh, open web and language stay hidden until the pointer is over the widget.
export function Frame({ title, meta, result, lang, toggleLang, width, children, extraTools, onResult }) {
  const t = T[lang];
  const [busy, setBusy] = useState(false);
  const act = async (...args) => {
    setBusy(true);
    const r = await ctl(...args);
    setBusy(false);
    if (r.state && onResult) onResult(r);
  };
  const state = result && result.state;
  const signedIn = state && state.signedIn;
  let body;
  if (!result) body = <p className={quiet}>…</p>;
  else if (!state) body = <><p>{t.missing}</p><p className={quiet}>{t.missingHint}</p></>;
  else if (!signedIn) {
    body = (
      <>
        <p className={quiet}>{t.signInHint}</p>
        <div className="line"><button className={primary} disabled={busy} onClick={() => act("login")}>{t.signIn}</button></div>
      </>
    );
  } else body = children(state, act);
  return (
    <div className={sheet} style={{ width }}>
      <header className={head}>
        <h1>{title}</h1>
        {signedIn && meta}
        <div className="tools">
          {extraTools}
          <span className="aux">
            {signedIn && <button className={busy ? "busy" : ""} aria-label={t.refresh} title={t.refresh} onClick={() => act("refresh")}><Icon name="refresh" /></button>}
            {state && state.webUrl && <button aria-label={t.web} title={t.web} onClick={() => act("open-web")}><Icon name="web" /></button>}
            <button onClick={toggleLang}>{t.lang}</button>
          </span>
        </div>
      </header>
      <div className={ruled}>
        {signedIn && !state.online && <p className={`${quiet} warn`} role="status">{t.offline}</p>}
        {body}
      </div>
    </div>
  );
}

export function Check({ checked, disabled, label, onClick }) {
  return (
    <button className={check} role="checkbox" aria-checked={checked} aria-label={label} disabled={disabled} onClick={onClick}>
      {checked && <svg width="10" height="10" viewBox="0 0 12 12" aria-hidden="true"><path d="M2 6.5 5 9l5-6" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" /></svg>}
    </button>
  );
}
