// Draws the widget artwork (olive branch, grasses, hills, sky) and saves it as PNG for desktop/release/art.
// Only needed when the artwork changes: node desktop/art-source/build_art.mjs <folder> (CHROMIUM_PATH picks a browser),
// then pack_art.py shrinks the drawings into desktop/release/art. The widgets only read those finished files.
import { createRequire } from "node:module";
import { mkdirSync } from "node:fs";
import { join } from "node:path";
const { chromium } = createRequire(import.meta.url)("playwright");

const out = process.argv[2];
mkdirSync(out, { recursive: true });
export const GROW = 14, SWAY = 24;

const themes = {
  dark: {
    paper: "#121613", glow: "183,205,170", glowA: 0.15, warm: "246,196,130", warmA: 0.05,
    leaf: [["#7f9a72", "#587355"], ["#6b8862", "#48624a"], ["#a9bb9d", "#7f957a"]], far: ["#33463a", "#2a3b30"], rib: "#c4d3b6",
    stem: "#7c7758", olive: ["#8a6a78", "#5b4152"], shine: "#d9c3cc",
    grass: ["#6f8a63", "#58724f", "#3d5341"], seed: ["#d8c795", "#b3a16d"], petal: ["#e9dfc4", "#c9b98d"],
    hills: [["#1c261e", 0.9], ["#1a231c", 0.95], ["#161e18", 1]], mist: "#2b3a2e", tree: "#223026", treeHi: "#30432f",
  },
  light: {
    paper: "#fdfaf4", glow: "244,214,160", glowA: 0.34, warm: "236,170,120", warmA: 0.05,
    leaf: [["#93ab7c", "#6d8959"], ["#a3b98c", "#7d9868"], ["#c3d0ae", "#9fb389"]], far: ["#dfe6d0", "#d3ddc3"], rib: "#eef2e2",
    stem: "#9a8a62", olive: ["#8d6f7e", "#6a4c5e"], shine: "#efdfe6",
    grass: ["#93ab7c", "#aabd94", "#c9d5b8"], seed: ["#cda95c", "#b58f45"], petal: ["#f0b9a4", "#dd9780"],
    hills: [["#edefe0", 0.95], ["#e4e9d5", 0.95], ["#dbe2ca", 1]], mist: "#fdfaf4", tree: "#c0cdab", treeHi: "#d0dbbd",
  },
};

const rng = (seed) => () => ((seed = Math.imul(seed ^ (seed >>> 15), 1 | seed)), (seed ^= seed + Math.imul(seed ^ (seed >>> 7), 61 | seed)), ((seed ^ (seed >>> 14)) >>> 0) / 4294967296);
const smooth = (x) => { x = Math.min(1, Math.max(0, x)); return x * x * (3 - 2 * x); };
const f = (n) => n.toFixed(2);

function leaf(x, y, angle, length, width, [light, shade], rib, scale) {
  if (scale <= 0.02) return "";
  const l = length * scale, w = width * scale;
  const half = (s) => `M0 0C${f(l * 0.28)} ${f(s * w)} ${f(l * 0.7)} ${f(s * w * 0.82)} ${f(l)} 0Z`;
  return `<g transform="translate(${f(x)} ${f(y)}) rotate(${f(angle)})"><path d="${half(-1)}" fill="${light}"/><path d="${half(1)}" fill="${shade}"/>`
    + `<path d="M0 0H${f(l * 0.9)}" stroke="${rib}" stroke-width=".55" opacity=".55"/></g>`;
}

// A stem is integrated point by point so a small bend near the base moves everything after it, like a real twig.
function twig({ x, y, angle, curve, length, sway, phase }, t, grow) {
  const points = [], n = 44;
  let a = angle;
  for (let i = 0; i <= n * Math.min(1, grow); i++) {
    const u = i / n;
    points.push({ x, y, a, u });
    a = angle + curve * u + sway * u * Math.sin(2 * Math.PI * t + phase + u * 1.1);
    x += Math.cos((a * Math.PI) / 180) * (length / n);
    y += Math.sin((a * Math.PI) / 180) * (length / n);
  }
  return points;
}
const line = (p) => p.map((q, i) => `${i ? "L" : "M"}${f(q.x)} ${f(q.y)}`).join("");

function branch(c, spec, t, grow, seed, far) {
  const r = rng(seed), stem = twig(spec, t, grow);
  if (!stem.length) return "";
  let back = "", front = "", fruit = "";
  const nodes = spec.nodes;
  for (let i = 0; i < nodes; i++) {
    const u = 0.1 + (0.9 * i) / nodes, at = stem[Math.round(u * 44)];
    const spread = 34 + r() * 26, len = (spec.leaf ?? 34) * (1 - 0.42 * u) * (0.85 + r() * 0.35), tone = Math.floor(r() * 3), fl = r() * 6.28, hasFruit = r();
    if (!at) continue;
    const s = smooth((grow - u) / 0.3);
    for (const side of [-1, 1]) {
      const wob = 3.2 * Math.sin(2 * Math.PI * t + fl + side);
      const drawn = leaf(at.x, at.y, at.a + side * spread + wob, len * (side > 0 ? 1 : 0.9), len * 0.17, far ? c.far : c.leaf[(tone + (side > 0 ? 1 : 0)) % 3], far ? c.far[0] : c.rib, s);
      if (side > 0) front += drawn; else back += drawn;
    }
    if (!far && hasFruit > 0.55 && u < 0.85) {
      const ox = at.x + 2 + 1.2 * Math.sin(2 * Math.PI * t + fl), oy = at.y + 9 * s;
      fruit += `<path d="M${f(at.x)} ${f(at.y)}L${f(ox)} ${f(oy)}" stroke="${c.stem}" stroke-width=".8"/><g transform="translate(${f(ox)} ${f(oy + 5 * s)}) scale(${f(s)})"><ellipse rx="4.1" ry="5.6" fill="${c.olive[1]}"/><ellipse cx="-.7" cy="-.8" rx="3" ry="4.3" fill="${c.olive[0]}"/><ellipse cx="-1.5" cy="-2.2" rx=".8" ry="1.4" fill="${c.shine}" opacity=".75"/></g>`;
    }
  }
  const tip = stem.at(-1);
  front += leaf(tip.x, tip.y, tip.a, (spec.leaf ?? 34) * 0.62, 4.4, far ? c.far : c.leaf[0], far ? c.far[0] : c.rib, smooth((grow - 0.92) / 0.25));
  return `${back}<path d="${line(stem)}" fill="none" stroke="${far ? c.far[1] : c.stem}" stroke-width="${far ? 1.6 : 1.9}" stroke-linecap="round"/>${fruit}${front}`;
}

function olive(c, t, g) {  // hangs from the top right corner
  const g2 = g * 1.35;
  return `<g opacity=".8">${branch(c, { x: 236, y: 34, angle: 170, curve: -46, length: 150, sway: 2.6, phase: 1.4, nodes: 8, leaf: 36 }, t, g2, 77, true)}</g>`
    + branch(c, { x: 238, y: -6, angle: 158, curve: -30, length: 205, sway: 2.4, phase: 0, nodes: 11, leaf: 35 }, t, g2, 21)
    + branch(c, { x: 226, y: -4, angle: 118, curve: -26, length: 118, sway: 3.2, phase: 0.8, nodes: 7, leaf: 30 }, t, g2 - 0.12, 5);
}

function grasses(c, t, g) {  // rises from the bottom right corner
  const r = rng(91);
  let art = "";
  for (let i = 0; i < 30; i++) {
    // Shorter towards the left so the tuft leans out of the corner and leaves the text side clear.
    const far = i < 12, x = 40 + 172 * Math.pow(r(), 0.72), k = Math.pow((x - 20) / 192, 1.1), tall = (far ? 34 : 40) + k * (far ? 70 : 62 + r() * 48), lean = -92 + (r() - 0.7) * 16, curve = (r() - 0.78) * 46, ph = x / 60;
    const stem = twig({ x, y: 192, angle: lean, curve, length: tall, sway: 5, phase: ph }, t, g * 1.3 - r() * 0.2);
    if (stem.length < 2) continue;
    const kind = far ? 0 : i % 4, tip = stem.at(-1), s = smooth((g - 0.68) / 0.3), colour = c.grass[far ? 2 : i % 2];
    art += `<path d="${line(stem)}" fill="none" stroke="${colour}" stroke-width="${far ? 1.2 : 1.5}" stroke-linecap="round" opacity="${far ? 0.7 : 1}"/>`;
    if (kind === 1) for (let k = 0; k < 9; k++) {  // wheat-like head
      const q = stem[Math.max(0, stem.length - 1 - k * 2)];
      for (const side of [-1, 1]) art += leaf(q.x, q.y, q.a + side * 26, 8.5, 2.1, c.seed, c.seed[1], s);
    }
    if (kind === 2) {  // small daisy
      for (let k = 0; k < 9; k++) art += leaf(tip.x, tip.y, tip.a + k * 40, 8.4, 2.2, c.petal, c.petal[1], s);
      art += `<circle cx="${f(tip.x)}" cy="${f(tip.y)}" r="${f(2.5 * s)}" fill="${c.seed[1]}"/>`;
    }
    if (kind === 3) {  // dandelion clock
      for (let k = 0; k < 18; k++) {
        const a = (k * 20 * Math.PI) / 180 + 0.1 * Math.sin(2 * Math.PI * t), R = 10.5 * s;
        const px = tip.x + Math.cos(a) * R, py = tip.y + Math.sin(a) * R;
        art += `<path d="M${f(tip.x)} ${f(tip.y)}L${f(px)} ${f(py)}" stroke="${c.petal[1]}" stroke-width=".5" opacity=".8"/><circle cx="${f(px)}" cy="${f(py)}" r=".95" fill="${c.petal[0]}"/>`;
      }
      art += `<circle cx="${f(tip.x)}" cy="${f(tip.y)}" r="${f(1.6 * s)}" fill="${c.seed[1]}"/>`;
    }
    if (kind === 0 && !far) for (const u of [10, 18, 27]) { const q = stem[u]; if (q) art += leaf(q.x, q.y, q.a + (u % 4 ? 32 : -32), 20, 3, c.leaf[u % 3], c.rib, smooth((g - u / 44) / 0.3)); }
  }
  return art;
}

function hills(c) {  // one 1440px panorama; each widget shows its own stretch of it
  const W = 1440, H = 190;
  const ridge = (base, amp, seed) => {
    const r = rng(seed), waves = [1, 2, 3, 5].map((k) => [k, (r() * 0.7 + 0.3) / k, r() * 6.28]);
    return (x) => base - amp * waves.reduce((s, [k, a, p]) => s + a * Math.sin((2 * Math.PI * k * x) / W + p), 0);
  };
  const path = (h) => { let d = `M0 ${H}`; for (let x = 0; x <= W; x += 6) d += `L${x} ${f(h(x))}`; return d + `L${W} ${H}Z`; };
  const h = [ridge(84, 20, 4), ridge(116, 17, 9), ridge(146, 13, 15)];
  const tree = (x, y, s, seed) => {
    const r = rng(seed); let blobs = "", hi = "";
    for (let i = 0; i < 26; i++) { const a = r() * 6.28, q = Math.sqrt(r()); const bx = Math.cos(a) * 21 * q, by = -33 + Math.sin(a) * 12.5 * q, br = 4 + r() * 4.5; blobs += `<circle cx="${f(bx)}" cy="${f(by)}" r="${f(br)}"/>`; if (i % 2) hi += `<circle cx="${f(bx - 1)}" cy="${f(by - 3)}" r="${f(br * 0.5)}"/>`; }
    return `<g transform="translate(${x} ${f(y)}) scale(${s})"><path d="M-3 2C-1-8-5-14-9-25M2 2C1-10 4-15 9-26M-1 0C0-12 0-18 0-30" stroke="${c.tree}" stroke-width="3" fill="none" stroke-linecap="round"/><g fill="${c.tree}">${blobs}</g><g fill="${c.treeHi}" opacity=".75">${hi}</g></g>`;
  };
  let trees = "";
  for (const [x, i, s, seed] of [[96, 1, 0.8, 2], [268, 0, 0.5, 3], [300, 0, 0.42, 6], [452, 1, 1.05, 8], [610, 0, 0.5, 11], [668, 1, 0.62, 12], [842, 1, 0.9, 14], [900, 1, 0.6, 18], [1010, 0, 0.5, 20], [1180, 1, 0.95, 22], [1330, 0, 0.55, 25]]) trees += `<!--${i}-->` + tree(x, h[i](x) + 2, s, seed);
  const [t0, t1] = [trees.split("<!--").filter((q) => q.startsWith("0")), trees.split("<!--").filter((q) => q.startsWith("1"))].map((q) => q.map((s) => s.slice(4)).join(""));
  const layer = (i) => `<path d="${path(h[i])}" fill="${c.hills[i][0]}" opacity="${c.hills[i][1]}"/>`;
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}"><defs><linearGradient id="m" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="${c.mist}" stop-opacity="0"/><stop offset="1" stop-color="${c.mist}" stop-opacity=".55"/></linearGradient></defs>${t0}${layer(0)}<rect y="70" width="${W}" height="60" fill="url(#m)"/>${t1}${layer(1)}${layer(2)}</svg>`;
}

// Paper with a soft light in the top right corner. Fine grain hides the colour steps an 8-bit gradient would show,
// and everything fades to the exact paper colour at the left and bottom edges so wider windows have no seam.
function paintSky(c) {
  const el = document.getElementById("sky"), g = el.getContext("2d"), W = el.width, H = el.height, image = g.createImageData(W, H);
  const rgb = [1, 3, 5].map((i) => parseInt(c.paper.slice(i, i + 2), 16)), glow = c.glow.split(",").map(Number), warm = c.warm.split(",").map(Number);
  let seed = 7;
  const random = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    const edge = Math.min(1, x / 140, (H - 1 - y) / 140);
    const near = Math.exp(-((x - 815) ** 2 / 2 / 150 ** 2 + (y - 10) ** 2 / 2 / 120 ** 2)) * c.glowA * edge;
    const low = Math.exp(-((x - 640) ** 2 / 2 / 220 ** 2 + (y - 250) ** 2 / 2 / 130 ** 2)) * c.warmA * edge;
    const noise = (random() + random() - 1) * (0.5 + 1.1 * edge), i = (y * W + x) * 4;
    for (let k = 0; k < 3; k++) {
      const v = rgb[k] + (glow[k] - rgb[k]) * near + (warm[k] - rgb[k]) * low;
      image.data[i + k] = Math.round(edge > 0 ? v + noise : rgb[k]);
    }
    image.data[i + 3] = 255;
  }
  g.putImageData(image, 0, 0);
}

const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH });
const page = await browser.newPage({ deviceScaleFactor: 1 });
async function shot(svg, w, h, name) {
  await page.setViewportSize({ width: w, height: h });
  await page.setContent(`<style>html,body{margin:0;background:transparent}svg{display:block}</style>${svg}`);
  await page.screenshot({ path: join(out, name), omitBackground: true, clip: { x: 0, y: 0, width: w, height: h } });
}
const plants = { olive: [olive, 236, 148], grass: [grasses, 236, 192] };
for (const [theme, c] of Object.entries(themes)) {
  for (const [name, [draw, w, h]] of Object.entries(plants)) {
    // All frames in one tall strip: growth first, then one seamless sway loop.
    let svg = "";
    for (let i = 0; i < GROW + SWAY; i++) {
      const grow = i < GROW ? (i + 1) / GROW : 1.4, t = i < GROW ? 0 : (i - GROW) / SWAY;
      svg += `<svg y="${i * h}" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}">${draw(c, t, grow)}</svg>`;
    }
    await shot(`<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h * (GROW + SWAY)}">${svg}</svg>`, w, h * (GROW + SWAY), `${name}-${theme}.png`);
  }
  await shot(hills(c), 1440, 190, `hills-${theme}.png`);
  await shot(`<canvas id="sky" width="900" height="620" style="display:block"></canvas><script>(${paintSky})(${JSON.stringify(c)})</script>`, 900, 620, `sky-${theme}.png`);
}
await browser.close();
