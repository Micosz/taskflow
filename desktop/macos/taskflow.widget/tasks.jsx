import { React, css } from "uebersicht";
import { command as ctlCommand, parse, ctl } from "./lib/ctl.js";
import { Frame, Check, T, useLang, useNow } from "./lib/components.jsx";
import { chip, quiet, tick, SERIF } from "./lib/theme.js";
import { courseInk, courseTabLabel } from "./lib/course-ink.js";
import { dateKey, addDays, dueAt, shortDate, time24, countdown } from "./lib/format.js";

const { useState } = React;

export const command = ctlCommand("state");
export const refreshFrequency = 30000; // Matches the companion's sync interval.
export const className = `top: 40px; left: 400px;`;
export const initialState = { result: null };
export const updateState = (event, previous) => {
  if (event.type === "UB/COMMAND_RAN") return { result: parse(event.output) };
  if (event.type === "RESULT") return { result: event.result.state ? event.result : previous.result };
  return previous;
};

const L = {
  th: { title: "งานที่ต้องส่ง", all: "ทั้งหมด", today: "วันนี้", week: "7 วัน", overdue: "เลยกำหนด",
    empty: "ไม่มีงานในมุมนี้ พักได้เลย", done: "ทำเสร็จ", next: "ถัดไป", dueToday: (n) => `วันนี้ ${n} งาน` },
  en: { title: "Due work", all: "All", today: "Today", week: "7 days", overdue: "Overdue",
    empty: "Nothing here, enjoy the break", done: "Mark done", next: "Next up", dueToday: (n) => `${n} due today` },
};
const MAX_ROWS = 5;

const views = {
  all: () => true,
  today: (t, today) => t.due_date === today,
  week: (t, today) => t.due_date >= today && t.due_date <= addDays(today, 6),
  overdue: (t, today, now) => dueAt(t).getTime() < now,
};

// Each task takes two ruled lines: title, then course, date and countdown.
// The first one takes three, with the countdown set large: it is the deadline that matters now.
const list = css`
  list-style: none; margin: 0; padding: 0;
  li { position: relative; display: grid; grid-template-columns: 16px 1fr; column-gap: 12px; }
  li > button { margin-top: 8px; }
  li .tk { top: 9px; }
  .title { font-weight: 500; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .meta { display: flex; gap: 8px; align-items: center; font-size: 12px; color: var(--QUIET); white-space: nowrap; }
  .meta .when { font-variant-numeric: tabular-nums; }
  .count { margin-left: auto; font-variant-numeric: tabular-nums; font-weight: 500; color: var(--INK); }
  .soon { color: var(--WARM_INK); }
  li.lead > button { margin-top: 40px; }
  li.lead .tk { top: 41px; height: 46px; }
  li.lead .title { font-size: 16px; }
  li.lead .big { font-family: ${SERIF}; font-size: 26px; font-weight: 500; letter-spacing: -.01em;
    font-variant-numeric: tabular-nums; }
  @media (prefers-reduced-motion: no-preference) {
    li { transition: opacity .3s ease-out, transform .3s ease-out; }
    li.leaving { opacity: 0; transform: translateX(8px); }
  }
`;

function Tasks({ result, dispatch }) {
  const [lang, toggleLang] = useLang();
  const [view, setView] = useState("all");
  const [leaving, setLeaving] = useState({});
  const [error, setError] = useState("");
  const now = useNow(1000); // Countdown ticks every second; data still refreshes every 30s.
  const l = L[lang];
  const today = dateKey(new Date(now));

  const complete = async (id) => {
    setLeaving((s) => ({ ...s, [id]: true })); // Optimistic: fade out now, restore on failure.
    const r = await ctl("complete", id);
    if (r.ok) dispatch({ type: "RESULT", result: r });
    else { setLeaving((s) => ({ ...s, [id]: false })); setError(T[lang].failed); setTimeout(() => setError(""), 4000); }
  };

  const meta = result && result.state && result.state.signedIn ? (
    <span className="meta">{l.dueToday(result.state.tasks.filter((t) => !t.completed && t.due_date === today).length)}</span>
  ) : null;

  return (
    <Frame title={l.title} meta={meta} result={result} lang={lang} toggleLang={toggleLang}
      onResult={(r) => dispatch({ type: "RESULT", result: r })} width={380}>
      {(state, act) => {
        const tasks = state.tasks.filter((t) => !t.completed && views[view](t, today, now))
          .sort((a, b) => dueAt(a) - dueAt(b));
        return (
          <div>
            <div role="group" style={{ display: "flex", gap: 16 }}>
              {Object.keys(views).map((v) => (
                <button key={v} className={chip} aria-pressed={view === v} onClick={() => setView(v)}>{l[v]}</button>
              ))}
            </div>
            {error && <p role="alert" className={`${quiet} warn`}>{error}</p>}
            {tasks.length === 0 ? <p className={quiet}>{l.empty}</p> : (
              <ul className={list}>
                {tasks.slice(0, MAX_ROWS).map((task, i) => {
                  const left = dueAt(task).getTime() - now;
                  const soon = left < 86400000 ? " soon" : "";
                  const ink = courseInk(task.category);
                  const lead = i === 0;
                  return (
                    <li key={task.id} className={`${lead ? "lead" : ""}${leaving[task.id] ? " leaving" : ""}`}>
                      <Check checked={!!leaving[task.id]} disabled={!state.online || leaving[task.id]}
                        label={`${l.done}: ${task.title}`} onClick={() => complete(task.id)} />
                      <i className={`${tick} tk`} style={{ background: ink }} />
                      <div style={{ minWidth: 0 }}>
                        {lead && (
                          <div className="meta"><span>{l.next}</span><span>{courseTabLabel(task.category)}</span>
                            <span className="when" style={{ marginLeft: "auto" }}>{shortDate(task.due_date, lang)} {time24(task)}</span></div>
                        )}
                        <div className="title">{task.title}</div>
                        {lead ? <div className={`big${soon}`}>{countdown(left, lang)}</div> : (
                          <div className="meta">
                            <span>{courseTabLabel(task.category)}</span>
                            <span className="when">{shortDate(task.due_date, lang)} {time24(task)}</span>
                            <span className={`count${soon}`}>{countdown(left, lang)}</span>
                          </div>
                        )}
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
            {tasks.length > MAX_ROWS && (
              <button className="more" onClick={() => act("open-web")}>{T[lang].more(tasks.length - MAX_ROWS)}</button>
            )}
          </div>
        );
      }}
    </Frame>
  );
}

export const render = ({ result }, dispatch) => <Tasks result={result} dispatch={dispatch} />;
