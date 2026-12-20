import { run } from "uebersicht";
import { PYTHON, CTL } from "./paths.js";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

// Only fixed words and checked UUIDs ever reach the shell; titles/passwords go through dialogs.
export const command = (...args) => `"${PYTHON}" "${CTL}" ${args.join(" ")}`;

export function parse(output) {
  try { return JSON.parse(String(output).trim().split("\n").pop()); }
  catch { return { ok: false, error: "companion-offline" }; }
}

export async function ctl(...args) {
  if (args.slice(1).some((a) => !UUID.test(a) && a !== "true" && a !== "false")) {
    return { ok: false, error: "invalid-id" };
  }
  try { return parse(await run(command(...args))); }
  catch { return { ok: false, error: "companion-offline" }; }
}
