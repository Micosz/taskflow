import { css } from "uebersicht";

// Same palette as desktop/release/portable.py PALETTES, which follows the web notebook look.
const light = { PAPER: "#fdfaf4", FIELD: "#fffdf8", INK: "#232d2d", QUIET: "#56615c", FAINT: "#8a8273",
  RULE: "#e6dfd2", EDGE: "#c7bca9", OLIVE: "#526641", OLIVE_INK: "#fdfcf7", WASH: "#e7ebdc",
  MARGIN: "#e88b77", WARM_INK: "#843d28", WARM_WASH: "#fae3cf" };
const dark = { PAPER: "#121613", FIELD: "#1a201b", INK: "#f1efe7", QUIET: "#b8bfb3", FAINT: "#959d90",
  RULE: "#262d25", EDGE: "#3d4739", OLIVE: "#b7c6a9", OLIVE_INK: "#152112", WASH: "#253024",
  MARGIN: "#965e53", WARM_INK: "#f6c4a9", WARM_WASH: "#422e22" };
const vars = (p) => Object.entries(p).map(([k, v]) => `--${k}: ${v};`).join("\n");

export const FONT = `"Geist", -apple-system, "Noto Sans Thai", Thonburi, "Sukhumvit Set", sans-serif`;

// A ruled notebook sheet with a red margin line, slightly see-through over the wallpaper.
export const sheet = css`
  ${vars(light)}
  @media (prefers-color-scheme: dark) { ${vars(dark)} }
  box-sizing: border-box;
  font-family: ${FONT};
  color: var(--INK);
  background:
    linear-gradient(90deg, transparent 30px, var(--MARGIN) 30px, var(--MARGIN) 31px, transparent 31px),
    repeating-linear-gradient(transparent 0 27px, var(--RULE) 27px 28px),
    color-mix(in srgb, var(--PAPER) 90%, transparent);
  backdrop-filter: blur(18px) saturate(1.2);
  -webkit-backdrop-filter: blur(18px) saturate(1.2);
  border: 1px solid var(--EDGE);
  border-radius: 14px;
  box-shadow: 0 12px 32px rgba(20, 24, 20, .18);
  padding: 14px 16px 14px 42px;
  -webkit-font-smoothing: antialiased;
  * { box-sizing: border-box; }
  button { font: inherit; color: inherit; cursor: pointer; border: 0; background: none; }
  button:focus-visible { outline: 2px solid var(--OLIVE); outline-offset: 2px; border-radius: 6px; }
  @media (prefers-reduced-motion: no-preference) {
    button { transition: background .15s, box-shadow .15s, transform .15s; }
  }
`;

export const head = css`
  display: flex; align-items: baseline; justify-content: space-between; gap: 8px; margin-bottom: 8px;
  h1 { margin: 0; font-family: Georgia, serif; font-style: italic; font-weight: 400; font-size: 21px; letter-spacing: -.01em; }
  .tools { display: flex; gap: 2px; }
  .tools button { color: var(--QUIET); font-size: 12px; padding: 3px 7px; border-radius: 6px; }
  .tools button:hover { background: var(--WASH); color: var(--INK); }
`;

export const chip = css`
  font-size: 12px; padding: 3px 9px; border-radius: 999px; color: var(--QUIET);
  &:hover { background: var(--WASH); }
  &[aria-pressed="true"] { background: var(--OLIVE); color: var(--OLIVE_INK); }
`;

export const primary = css`
  background: var(--OLIVE) !important; color: var(--OLIVE_INK) !important;
  padding: 7px 14px; border-radius: 8px; font-weight: 600; font-size: 13px;
  &:hover { box-shadow: 0 2px 8px rgba(0,0,0,.18); }
`;

export const quiet = css`color: var(--QUIET); font-size: 12px;`;

export const check = css`
  flex: none; width: 20px; height: 20px; border-radius: 50%;
  border: 1.5px solid var(--EDGE) !important; background: var(--FIELD) !important;
  display: grid; place-items: center; padding: 0;
  &:hover:not(:disabled) { border-color: var(--OLIVE) !important; }
  &[aria-checked="true"] { background: var(--OLIVE) !important; border-color: var(--OLIVE) !important; color: var(--OLIVE_INK); }
  &:disabled { opacity: .45; cursor: default; }
`;
