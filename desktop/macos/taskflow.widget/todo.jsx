import { React, css } from "uebersicht";
import { command as ctlCommand, parse, ctl } from "./lib/ctl.js";
import { Frame, Check, T, useLang } from "./lib/components.jsx";
import { quiet } from "./lib/theme.js";

const { useState } = React;

export const command = ctlCommand("state");
export const refreshFrequency = 30000;
export const className = `top: 470px; left: 410px;`;
export const initialState = { result: null };
export const updateState = (event, previous) => {
  if (event.type === "UB/COMMAND_RAN") return { result: parse(event.output) };
  if (event.type === "RESULT") return { result: event.result.state ? event.result : previous.result };
  return previous;
};

const L = { th: { title: "Todo", add: "+ เพิ่ม", empty: "ยังไม่มีรายการ", toggle: "ติ๊ก" },
  en: { title: "Todo", add: "+ Add", empty: "No to-dos yet", toggle: "Toggle" } };

const list = css`
  list-style: none; margin: 0; padding: 0; max-height: 260px; overflow-y: auto;
  li { display: flex; gap: 10px; align-items: center; padding: 5px 0; font-size: 14px; min-height: 28px; }
  li.done span { text-decoration: line-through; color: var(--FAINT); }
  span { overflow-wrap: anywhere; }
`;

function Todo({ result, dispatch }) {
  const [lang, toggleLang] = useLang();
  const [error, setError] = useState("");
  const l = L[lang];
  const act = async (...args) => {
    const r = await ctl(...args);
    if (r.state) dispatch({ type: "RESULT", result: r });
    if (!r.ok && r.error !== "cancelled") { setError(T[lang].failed); setTimeout(() => setError(""), 4000); }
  };
  const signedIn = result && result.state && result.state.signedIn;
  const online = signedIn && result.state.todoOnline;
  // Typing inside desktop-level widgets is unreliable, so adding uses a macOS dialog.
  const add = signedIn ? <button disabled={!online} onClick={() => act("todo-add")}>{l.add}</button> : null;
  return (
    <Frame title={l.title} result={result} lang={lang} toggleLang={toggleLang} onResult={(r) => dispatch({ type: "RESULT", result: r })} width={320} extraTools={add}>
      {(state) => {
        const todos = [...state.todos].sort((a, b) => a.completed - b.completed);
        return (
          <div>
            {error && <p role="alert" className={quiet} style={{ color: "var(--WARM_INK)" }}>{error}</p>}
            {todos.length === 0 ? <p className={quiet}>{l.empty}</p> : (
              <ul className={list}>
                {todos.map((t) => (
                  <li key={t.id} className={t.completed ? "done" : ""}>
                    <Check checked={t.completed} disabled={!state.todoOnline} label={`${l.toggle}: ${t.title}`}
                      onClick={() => act("todo-toggle", t.id, String(!t.completed))} />
                    <span>{t.title}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        );
      }}
    </Frame>
  );
}

export const render = ({ result }, dispatch) => <Todo result={result} dispatch={dispatch} />;
