import { React, css } from "uebersicht";
import { command as ctlCommand, parse } from "./lib/ctl.js";
import { Frame, Icon, T, useLang, useNow } from "./lib/components.jsx";
import { quiet, tick } from "./lib/theme.js";
import { courseInk, courseTabLabel } from "./lib/course-ink.js";
import { dateKey, fromKey, dueAt, time24, monthTitle, calendarDays, shortDate, WEEKDAYS } from "./lib/format.js";

const { useState } = React;

export const command = ctlCommand("state");
export const refreshFrequency = 60000;
export const className = `top: 40px; left: 40px;`;
export const initialState = { result: null };
export const updateState = (event, previous) => {
  if (event.type === "UB/COMMAND_RAN") return { result: parse(event.output) };
  if (event.type === "RESULT") return { result: event.result };
  return previous;
};

const L = { th: { prev: "เดือนก่อน", next: "เดือนถัดไป", today: "วันนี้", none: "ไม่มีงานส่ง" },
  en: { prev: "Previous month", next: "Next month", today: "Today", none: "Nothing due" } };
const AGENDA_ROWS = 2;

// One 32px ruled line per week. Days with work get a pen underline in each course's ink, drawn on the rule.
const grid = css`
  display: grid; grid-template-columns: repeat(7, 1fr); text-align: center;
  .wd { font-size: 11px; color: var(--QUIET); }
  .wd.sun { color: var(--WARM_INK); }
  button { position: relative; height: 32px; font-size: 13px; font-variant-numeric: tabular-nums; }
  button .n { position: absolute; top: 3px; left: 50%; width: 24px; height: 22px; margin-left: -12px;
    border-radius: 11px; line-height: 22px; }
  button:hover .n { background: color-mix(in srgb, var(--INK) 7%, transparent); }
  button.out { color: var(--FAINT); }
  button[aria-pressed="true"] .n { box-shadow: inset 0 0 0 1.5px var(--INK); }
  button.today .n { background: var(--OLIVE); color: var(--OLIVE_INK); font-weight: 600; box-shadow: none; }
  .ink { position: absolute; left: 0; right: 0; top: 26px; display: flex; justify-content: center; gap: 2px; }
  .ink i { width: 7px; height: 2px; border-radius: 1px; }
`;

const agenda = css`
  .date { font-size: 12px; font-weight: 500; color: var(--QUIET); }
  .row { position: relative; display: flex; align-items: center; gap: 8px; height: 32px; }
  .row .tt { flex: 1; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .row .when { font-size: 12px; color: var(--QUIET); white-space: nowrap; font-variant-numeric: tabular-nums; }
`;

function Calendar({ result, dispatch }) {
  const [lang, toggleLang] = useLang();
  const now = useNow(60000);
  const today = dateKey(new Date(now));
  const thisMonth = new Date(fromKey(today).getFullYear(), fromKey(today).getMonth(), 1);
  const [month, setMonth] = useState(thisMonth);
  const [picked, setPicked] = useState(today);
  const l = L[lang];
  const shift = (n) => setMonth(new Date(month.getFullYear(), month.getMonth() + n, 1));
  const away = month.getTime() !== thisMonth.getTime();
  const nav = (
    <>
      {away && <button onClick={() => { setMonth(thisMonth); setPicked(today); }}>{l.today}</button>}
      <button aria-label={l.prev} title={l.prev} onClick={() => shift(-1)}><Icon name="prev" /></button>
      <button aria-label={l.next} title={l.next} onClick={() => shift(1)}><Icon name="next" /></button>
    </>
  );
  return (
    <Frame title={monthTitle(month, lang)} result={result} lang={lang} toggleLang={toggleLang}
      onResult={(r) => dispatch({ type: "RESULT", result: r })} width={336} extraTools={nav}>
      {(state, act) => {
        const byDay = {};
        for (const t of state.tasks) if (!t.completed) (byDay[t.due_date] = byDay[t.due_date] || []).push(t);
        const dayTasks = (byDay[picked] || []).sort((a, b) => dueAt(a) - dueAt(b));
        return (
          <div>
            <div className={grid}>
              {WEEKDAYS[lang].map((w, i) => <span key={w} className={`wd${i === 0 ? " sun" : ""}`}>{w}</span>)}
              {calendarDays(month).map((key) => {
                const d = fromKey(key), tasks = byDay[key] || [];
                const colors = [...new Set(tasks.map((t) => courseInk(t.category)))].slice(0, 3);
                return (
                  <button key={key} aria-pressed={picked === key} onClick={() => setPicked(key)}
                    aria-label={`${shortDate(key, lang)}${tasks.length ? `, ${tasks.length}` : ""}`}
                    className={`${d.getMonth() !== month.getMonth() ? "out" : ""} ${key === today ? "today" : ""}`}>
                    <span className="n">{d.getDate()}</span>
                    {colors.length > 0 && <span className="ink">{colors.map((c) => <i key={c} style={{ background: c }} />)}</span>}
                  </button>
                );
              })}
            </div>
            <div className={agenda}>
              <p className="date">{picked === today ? `${l.today}, ${shortDate(picked, lang)}` : shortDate(picked, lang)}</p>
              {dayTasks.length === 0 ? <p className={quiet}>{l.none}</p> : dayTasks.slice(0, AGENDA_ROWS).map((t) => (
                <div key={t.id} className="row">
                  <i className={tick} style={{ background: courseInk(t.category) }} />
                  <span className="tt">{t.title}</span>
                  <span className="when">{courseTabLabel(t.category)} {time24(t)}</span>
                </div>
              ))}
              {dayTasks.length > AGENDA_ROWS && (
                <button className="more" onClick={() => act("open-web")}>{T[lang].more(dayTasks.length - AGENDA_ROWS)}</button>
              )}
            </div>
          </div>
        );
      }}
    </Frame>
  );
}

export const render = ({ result }, dispatch) => <Calendar result={result} dispatch={dispatch} />;
