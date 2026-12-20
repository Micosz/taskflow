const TH_MONTHS = ["ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.", "ก.ค.", "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค."];
const TH_MONTHS_FULL = ["มกราคม", "กุมภาพันธ์", "มีนาคม", "เมษายน", "พฤษภาคม", "มิถุนายน",
  "กรกฎาคม", "สิงหาคม", "กันยายน", "ตุลาคม", "พฤศจิกายน", "ธันวาคม"];
const EN_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const EN_MONTHS_FULL = ["January", "February", "March", "April", "May", "June", "July",
  "August", "September", "October", "November", "December"];
export const WEEKDAYS = { th: ["อา", "จ", "อ", "พ", "พฤ", "ศ", "ส"], en: ["Su", "Mo", "Tu", "We", "Th", "Fr", "Sa"] };

// Same as toDateKey in src/lib: local calendar day.
export function dateKey(date = new Date()) {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}
export function fromKey(key) {
  const [y, m, d] = key.split("-").map(Number);
  return new Date(y, m - 1, d);
}
export const addDays = (key, n) => { const d = fromKey(key); d.setDate(d.getDate() + n); return dateKey(d); };

// Same rule as the web app and bridge.due_at: no time means end of that day.
export function dueAt(task) {
  const [h, mi, s] = (task.due_time || "23:59:59").split(":").map(Number);
  const d = fromKey(task.due_date);
  d.setHours(h, mi, s || 0);
  return d;
}

export function shortDate(key, lang) {
  const d = fromKey(key);
  return lang === "th" ? `${d.getDate()} ${TH_MONTHS[d.getMonth()]}` : `${d.getDate()} ${EN_MONTHS[d.getMonth()]}`;
}
export function monthTitle(date, lang) {
  return lang === "th"
    ? `${TH_MONTHS_FULL[date.getMonth()]} ${date.getFullYear() + 543}`
    : `${EN_MONTHS_FULL[date.getMonth()]} ${date.getFullYear()}`;
}
export const time24 = (task) => (task.due_time ? task.due_time.slice(0, 5) : "");

export function countdown(ms, lang) {
  const th = lang === "th";
  if (ms <= 0) return th ? "เลยกำหนด" : "Overdue";
  const s = Math.floor(ms / 1000), d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600),
    m = Math.floor((s % 3600) / 60), sec = s % 60;
  if (d > 0) return th ? `${d} วัน ${h} ชม.` : `${d}d ${h}h`;
  const pad = (n) => String(n).padStart(2, "0");
  return `${pad(h)}:${pad(m)}:${pad(sec)}`;
}

// Same calendar grid as getCalendarDays: weeks start on Sunday.
export function calendarDays(month) {
  const first = new Date(month.getFullYear(), month.getMonth(), 1);
  const offset = first.getDay();
  const days = new Date(first.getFullYear(), first.getMonth() + 1, 0).getDate();
  return Array.from({ length: Math.ceil((offset + days) / 7) * 7 }, (_, i) =>
    dateKey(new Date(first.getFullYear(), first.getMonth(), 1 - offset + i)));
}
