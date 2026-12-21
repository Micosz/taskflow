import { css } from "uebersicht";

// Same palette as desktop/release/portable.py PALETTES, which follows the web notebook look.
const light = { PAPER: "#fdfaf4", FIELD: "#fffdf8", INK: "#232d2d", QUIET: "#56615c", FAINT: "#8a8273",
  RULE: "#e9e2d5", EDGE: "#c7bca9", OLIVE: "#526641", OLIVE_INK: "#fdfcf7", WASH: "#e7ebdc",
  MARGIN: "#e88b77", WARM_INK: "#843d28", WARM_WASH: "#fae3cf", HAIR: "rgba(35, 45, 45, .1)" };
const dark = { PAPER: "#121613", FIELD: "#1a201b", INK: "#f1efe7", QUIET: "#b8bfb3", FAINT: "#7f877a",
  RULE: "#252c24", EDGE: "#3d4739", OLIVE: "#b7c6a9", OLIVE_INK: "#152112", WASH: "#253024",
  MARGIN: "#965e53", WARM_INK: "#f6c4a9", WARM_WASH: "#422e22", HAIR: "rgba(241, 239, 231, .1)" };
const vars = (p) => Object.entries(p).map(([k, v]) => `--${k}: ${v};`).join("\n");

export const FONT = `-apple-system, "Sukhumvit Set", Thonburi, sans-serif`;
// Titles: New York for Latin, Sukhumvit Set for Thai (no Thai serif pairs well, and slanted Thai reads badly).
export const SERIF = `ui-serif, "New York", Charter, "Sukhumvit Set", serif`;

// Everything in a widget body sits on a 32px ruled line, like writing in a notebook.
const LINE = 32;
const LEFT = 56; // Content starts here; the red margin line is at 40.
const RIGHT = 20;

export const sheet = css`
  ${vars(light)}
  @media (prefers-color-scheme: dark) { ${vars(dark)} }
  position: relative;
  box-sizing: border-box;
  font-family: ${FONT};
  font-size: 14px;
  color: var(--INK);
  background: color-mix(in srgb, var(--PAPER) 94%, transparent);
  backdrop-filter: blur(20px) saturate(1.1);
  -webkit-backdrop-filter: blur(20px) saturate(1.1);
  border-radius: 10px;
  box-shadow: 0 0 0 1px var(--HAIR), 0 1px 2px rgba(0, 0, 0, .06), 0 14px 32px -12px rgba(0, 0, 0, .32);
  padding: 0 ${RIGHT}px 0 ${LEFT}px;
  overflow: hidden;
  -webkit-font-smoothing: antialiased;
  &::before {
    content: ""; position: absolute; top: 0; bottom: 0; left: 39px; width: 1px;
    background: var(--MARGIN); opacity: .75; pointer-events: none; z-index: 1;
  }
  * { box-sizing: border-box; }
  p { margin: 0; }
  button { font: inherit; color: inherit; cursor: pointer; border: 0; background: none; padding: 0; }
  button:disabled { cursor: default; opacity: .45; }
  button:focus-visible { outline: 2px solid var(--OLIVE); outline-offset: 2px; border-radius: 6px; }
  &:hover .aux, &:focus-within .aux { opacity: 1; }
  @media (prefers-reduced-motion: no-preference) {
    button { transition: background-color .15s ease-out, color .15s ease-out, opacity .2s ease-out; }
    .busy svg { animation: tf-spin .9s linear infinite; }
  }
  @keyframes tf-spin { to { transform: rotate(360deg); } }
`;

// The blank band at the top of a notebook page, closed by a firmer rule.
export const head = css`
  display: flex; align-items: center; gap: 8px; height: 56px;
  margin: 0 -${RIGHT}px 0 -${LEFT}px; padding: 4px ${RIGHT - 8}px 0 ${LEFT}px;
  border-bottom: 1px solid var(--EDGE);
  h1 { flex: 1; min-width: 0; margin: 0; font-family: ${SERIF}; font-weight: 500; font-size: 22px; line-height: 28px;
    letter-spacing: -.01em; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .meta { font-size: 12px; color: var(--QUIET); font-variant-numeric: tabular-nums; white-space: nowrap; }
  .tools, .aux { display: flex; align-items: center; gap: 2px; }
  .aux { opacity: 0; }
  .tools button { height: 28px; min-width: 28px; padding: 0 6px; border-radius: 6px; color: var(--QUIET);
    font-size: 12px; display: inline-flex; align-items: center; justify-content: center; gap: 4px; }
  .tools button:hover:not(:disabled) { background: color-mix(in srgb, var(--INK) 7%, transparent); color: var(--INK); }
`;

// Body: ruled lines run edge to edge and through the bottom padding.
export const ruled = css`
  margin: 0 -${RIGHT}px 0 -${LEFT}px; padding: 0 ${RIGHT}px 16px ${LEFT}px;
  line-height: ${LINE}px;
  background: repeating-linear-gradient(to bottom, transparent 0 ${LINE - 6}px,
    var(--RULE) ${LINE - 6}px ${LINE - 5}px, transparent ${LINE - 5}px ${LINE}px);
  .line { height: ${LINE}px; display: flex; align-items: center; gap: 8px; }
  .more { color: var(--QUIET); font-size: 12px; }
  .more:hover { color: var(--INK); text-decoration: underline; text-underline-offset: 3px; }
  .warn { color: var(--WARM_INK); }
`;

// Filter tabs read like a word underlined in pen, the stroke landing on the ruled line.
export const chip = css`
  font-size: 13px; line-height: ${LINE}px; color: var(--QUIET);
  &:hover { color: var(--INK); }
  &[aria-pressed="true"] { color: var(--INK); font-weight: 500; text-decoration: underline 2px var(--OLIVE);
    text-underline-offset: 6px; }
`;

export const primary = css`
  background: var(--OLIVE) !important; color: var(--OLIVE_INK) !important;
  height: 28px; padding: 0 14px !important; border-radius: 8px; font-weight: 500; font-size: 13px;
  &:hover { background: color-mix(in srgb, var(--OLIVE) 88%, var(--INK)) !important; }
`;

export const quiet = css`color: var(--QUIET); font-size: 13px;`;

// A course-colored mark sitting on the red margin line, like a highlighter tick in the margin.
export const tick = css`
  position: absolute; left: -20px; width: 6px; height: 14px; border-radius: 3px; z-index: 2;
`;

export const check = css`
  flex: none; width: 16px; height: 16px; border-radius: 4px;
  border: 1.5px solid var(--EDGE) !important; background: var(--FIELD) !important;
  display: grid; place-items: center; padding: 0;
  &:hover:not(:disabled) { border-color: var(--OLIVE) !important; }
  &[aria-checked="true"] { background: var(--OLIVE) !important; border-color: var(--OLIVE) !important; color: var(--OLIVE_INK); }
`;
