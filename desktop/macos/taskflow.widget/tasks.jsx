import { React, css } from "uebersicht";
import { command as ctlCommand, parse, ctl } from "./lib/ctl.js";
import { Frame, Check, T, useLang, useNow } from "./lib/components.jsx";
import { chip, quiet } from "./lib/theme.js";
import { courseInk, courseTabLabel } from "./lib/course-ink.js";
import { dateKey, addDays, dueAt, shortDate, time24, countdown } from "./lib/format.js";

const { useState } = React;

export const command = ctlCommand("state");
export const refreshFrequency = 30000; // Matches the companion's sync interval.
export const className = `top: 40px; left: 390px;`;
export const initialState = { result: null };
export const updateState = (event, previous) => {
  if (event.type === "UB/COMMAND_RAN") return { result: parse(event.output) };
  if (event.type === "RESULT") return { result: event.result.state ? event.result : previous.result };
  return previous;
};

const L = {
  th: { title: "งานที่ต้องส่ง", all: "ทั้งหมด", today: "วันนี้", week: "7 วัน", overdue: "เลยกำหนด",
    empty: "ไม่มีงานในมุมนี้ พักได้เลย", done: "ทำเสร็จ", dueToday: (n) => `วันนี้ ${n} งาน` },
  en: { title: "Due work", all: "All", today: "Today", week: "7 days", overdue: "Overdue",
    empty: "Nothing here. Enjoy the break.", done: "Mark done", dueToday: (n) => `${n} due today` },
};

const views = {
  all: () => true,
  today: (t, today) => t.due_date === today,
  week: (t, today) => t.due_date >= today && t.due_date <= addDays(today, 6),
  overdue: (t, today, now) => dueAt(t).getTime() < now,
};

const list = css`
  list-style: none; margin: 4px 0 0; padding: 0; max-height: 360px; overflow-y: auto;
  li { display: flex; gap: 10px; align-items: flex-start; padding: 7px 0; min-height: 28px; }
  @media (prefers-reduced-motion: no-preference) {
    li { transition: opacity .35s, transform .35s; }
    li.leaving { opacity: 0; transform: translateX(12px); }
  }
  .title { font-size: 14px; font-weight: 600; line-height: 1.35; overflow-wrap: anywhere; }
  .meta { display: flex; gap: 8px; align-items: center; margin-top: 2px; font-size: 12px; color: var(--QUIET); }
  .course { display: inline-flex; align-items: center; gap: 5px; }
  .course i { width: 8px; height: 8px; border-radius: 2px; display: inline-block; }
  .count { margin-left: auto; font-variant-numeric: tabular-nums; font-weight: 600; color: var(--INK); white-space: nowrap; }
  .count.soon { color: var(--WARM_INK); }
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

  const tools = result && result.state && result.state.signedIn ? (
    <span className={quiet} style={{ alignSelf: "center", marginRight: 4 }}>
      {l.dueToday(result.state.tasks.filter((t) => !t.completed && t.due_date === today).length)}
    </span>
  ) : null;

  return (
    <Frame title={l.title} result={result} lang={lang} toggleLang={toggleLang} onResult={(r) => dispatch({ type: "RESULT", result: r })} width={340} extraTools={tools}>
      {(state) => {
        const tasks = state.tasks.filter((t) => !t.completed && views[view](t, today, now))
          .sort((a, b) => dueAt(a) - dueAt(b));
        return (
          <div>
            <div role="group" style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
              {Object.keys(views).map((v) => (
                <button key={v} className={chip} aria-pressed={view === v} onClick={() => setView(v)}>{l[v]}</button>
              ))}
            </div>
            {error && <p role="alert" className={quiet} style={{ color: "var(--WARM_INK)" }}>{error}</p>}
            {tasks.length === 0 ? <p className={quiet} style={{ padding: "10px 0" }}>{l.empty}</p> : (
              <ul className={list}>
                {tasks.map((task) => {
                  const left = dueAt(task).getTime() - now;
                  return (
                    <li key={task.id} className={leaving[task.id] ? "leaving" : ""}>
                      <Check checked={!!leaving[task.id]} disabled={!state.online || leaving[task.id]}
                        label={`${l.done}: ${task.title}`} onClick={() => complete(task.id)} />
                      <div style={{ flex: 1, minWidth: 0 }}>
                        <div className="title">{task.title}</div>
                        <div className="meta">
                          <span className="course"><i style={{ background: courseInk(task.category) }} />{courseTabLabel(task.category)}</span>
                          <span>{shortDate(task.due_date, lang)} {time24(task)}</span>
                          <span className={`count${left < 86400000 ? " soon" : ""}`}>{countdown(left, lang)}</span>
                        </div>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        );
      }}
    </Frame>
  );
}

export const render = ({ result }, dispatch) => <Tasks result={result} dispatch={dispatch} />;
