import { React, css } from "uebersicht";
import { command as ctlCommand, parse } from "./lib/ctl.js";
import { Frame, useLang, useNow } from "./lib/components.jsx";
import { quiet } from "./lib/theme.js";
import { courseInk, courseTabLabel } from "./lib/course-ink.js";
import { dateKey, fromKey, dueAt, time24, monthTitle, calendarDays, shortDate, WEEKDAYS } from "./lib/format.js";

const { useState } = React;

export const command = ctlCommand("state");
export const refreshFrequency = 60000;
export const className = `top: 40px; left: 410px;`;
export const initialState = { result: null };
export const updateState = (event, previous) => {
  if (event.type === "UB/COMMAND_RAN") return { result: parse(event.output) };
  if (event.type === "RESULT") return { result: event.result };
  return previous;
};

const L = { th: { title: "ปฏิทิน", prev: "เดือนก่อน", next: "เดือนถัดไป", today: "วันนี้", none: "ไม่มีงานวันนี้" },
  en: { title: "Calendar", prev: "Previous month", next: "Next month", today: "Today", none: "Nothing due" } };

const grid = css`
  display: grid; grid-template-columns: repeat(7, 1fr); gap: 2px; text-align: center;
  .wd { font-size: 11px; color: var(--QUIET); padding: 2px 0 4px; }
  button { height: 36px; border-radius: 8px; font-size: 13px; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px; font-variant-numeric: tabular-nums; }
  button:hover { background: var(--WASH); }
  button.out { color: var(--FAINT); }
  button.today span:first-child { background: var(--OLIVE); color: var(--OLIVE_INK); border-radius: 50%; width: 22px; height: 22px; display: grid; place-items: center; }
  button[aria-pressed="true"] { box-shadow: inset 0 0 0 1.5px var(--OLIVE); }
  .dots { display: flex; gap: 2px; height: 5px; }
  .dots i { width: 5px; height: 5px; border-radius: 50%; }
`;

function Calendar({ result, dispatch }) {
  const [lang, toggleLang] = useLang();
  const now = useNow(60000);
  const today = dateKey(new Date(now));
  const [month, setMonth] = useState(() => new Date(new Date().getFullYear(), new Date().getMonth(), 1));
  const [picked, setPicked] = useState(today);
  const l = L[lang];
  const shift = (n) => setMonth(new Date(month.getFullYear(), month.getMonth() + n, 1));
  const nav = (
    <>
      <button aria-label={l.prev} onClick={() => shift(-1)}>‹</button>
      <button onClick={() => { setMonth(new Date(fromKey(today).getFullYear(), fromKey(today).getMonth(), 1)); setPicked(today); }}>{l.today}</button>
      <button aria-label={l.next} onClick={() => shift(1)}>›</button>
    </>
  );
  return (
    <Frame title={l.title} result={result} lang={lang} toggleLang={toggleLang} onResult={(r) => dispatch({ type: "RESULT", result: r })} width={320} extraTools={nav}>
      {(state) => {
        const byDay = {};
        for (const t of state.tasks) if (!t.completed) (byDay[t.due_date] = byDay[t.due_date] || []).push(t);
        const dayTasks = (byDay[picked] || []).sort((a, b) => dueAt(a) - dueAt(b));
        return (
          <div>
            <p style={{ margin: "0 0 6px", fontWeight: 600 }}>{monthTitle(month, lang)}</p>
            <div className={grid}>
              {WEEKDAYS[lang].map((w) => <span key={w} className="wd">{w}</span>)}
              {calendarDays(month).map((key) => {
                const d = fromKey(key), tasks = byDay[key] || [];
                const colors = [...new Set(tasks.map((t) => courseInk(t.category)))].slice(0, 4);
                return (
                  <button key={key} aria-pressed={picked === key} onClick={() => setPicked(key)}
                    aria-label={`${shortDate(key, lang)}${tasks.length ? `, ${tasks.length}` : ""}`}
                    className={`${d.getMonth() !== month.getMonth() ? "out" : ""} ${key === today ? "today" : ""}`}>
                    <span>{d.getDate()}</span>
                    <span className="dots">{colors.map((c) => <i key={c} style={{ background: c }} />)}</span>
                  </button>
                );
              })}
            </div>
            <div style={{ borderTop: "1px solid var(--RULE)", marginTop: 8, paddingTop: 6 }}>
              <p className={quiet} style={{ margin: "0 0 4px" }}>{shortDate(picked, lang)}</p>
              {dayTasks.length === 0 ? <p className={quiet}>{l.none}</p> : dayTasks.map((t) => (
                <div key={t.id} style={{ display: "flex", gap: 8, alignItems: "baseline", padding: "3px 0", fontSize: 13 }}>
                  <i style={{ width: 8, height: 8, borderRadius: 2, background: courseInk(t.category), flex: "none" }} />
                  <span style={{ flex: 1, overflowWrap: "anywhere" }}>{t.title}</span>
                  <span className={quiet}>{courseTabLabel(t.category)} {time24(t)}</span>
                </div>
              ))}
            </div>
          </div>
        );
      }}
    </Frame>
  );
}

export const render = ({ result }, dispatch) => <Calendar result={result} dispatch={dispatch} />;
