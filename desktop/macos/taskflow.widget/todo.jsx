import { React, css } from "uebersicht";
import { command as ctlCommand, parse, ctl } from "./lib/ctl.js";
import { Frame, Check, Icon, T, useLang } from "./lib/components.jsx";
import { quiet } from "./lib/theme.js";

const { useState } = React;

export const command = ctlCommand("state");
export const refreshFrequency = 30000;
export const className = `top: 480px; left: 40px;`;
export const initialState = { result: null };
export const updateState = (event, previous) => {
  if (event.type === "UB/COMMAND_RAN") return { result: parse(event.output) };
  if (event.type === "RESULT") return { result: event.result.state ? event.result : previous.result };
  return previous;
};

const L = { th: { title: "สิ่งที่ต้องทำ", add: "เพิ่ม", empty: "ยังไม่มีรายการ กดเพิ่มได้เลย", toggle: "ติ๊ก" },
  en: { title: "To-do", add: "Add", empty: "No to-dos yet", toggle: "Toggle" } };
const MAX_ROWS = 8;

const list = css`
  list-style: none; margin: 0; padding: 0;
  li { display: flex; gap: 12px; align-items: center; height: 32px; }
  li span { flex: 1; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  li.done span { text-decoration: line-through; text-decoration-color: var(--FAINT); color: var(--FAINT); }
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
  const add = signedIn ? <button disabled={!online} onClick={() => act("todo-add")}><Icon name="plus" />{l.add}</button> : null;
  return (
    <Frame title={l.title} result={result} lang={lang} toggleLang={toggleLang} onResult={(r) => dispatch({ type: "RESULT", result: r })} width={336} extraTools={add}>
      {(state, frameAct) => {
        const todos = [...state.todos].sort((a, b) => a.completed - b.completed);
        return (
          <div>
            {error && <p role="alert" className={`${quiet} warn`}>{error}</p>}
            {todos.length === 0 ? <p className={quiet}>{l.empty}</p> : (
              <ul className={list}>
                {todos.slice(0, MAX_ROWS).map((t) => (
                  <li key={t.id} className={t.completed ? "done" : ""}>
                    <Check checked={t.completed} disabled={!state.todoOnline} label={`${l.toggle}: ${t.title}`}
                      onClick={() => act("todo-toggle", t.id, String(!t.completed))} />
                    <span>{t.title}</span>
                  </li>
                ))}
              </ul>
            )}
            {todos.length > MAX_ROWS && (
              <button className="more" onClick={() => frameAct("open-web")}>{T[lang].more(todos.length - MAX_ROWS)}</button>
            )}
          </div>
        );
      }}
    </Frame>
  );
}

export const render = ({ result }, dispatch) => <Todo result={result} dispatch={dispatch} />;
