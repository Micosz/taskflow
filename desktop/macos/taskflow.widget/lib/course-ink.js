// Same hash and colors as src/features/courses/course-stationery.ts and notebook.css.
const inks = { lilac: "#9676b6", sage: "#76916f", blue: "#6085ac", rose: "#b87986",
  peach: "#b97e61", sand: "#ac8b4f", slate: "#638d8e" };
const order = ["lilac", "sage", "blue", "rose", "peach", "sand", "slate"];

export const courseTabLabel = (category = "") => category.split(" — ")[0].trim();

export function courseInk(category) {
  let hash = 0;
  for (const char of courseTabLabel(category).toLowerCase()) {
    hash = (Math.imul(hash, 31) + char.charCodeAt(0)) >>> 0;
  }
  return inks[order[hash % order.length]];
}
