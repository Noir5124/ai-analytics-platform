import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const css = readFileSync(join(__dirname, "../index.css"), "utf8");

function block(selector: RegExp): string {
  const m = css.match(selector);
  if (!m) throw new Error(`block not found: ${selector}`);
  return m[1];
}

type RGB = [number, number, number];

function vars(body: string): Record<string, string> {
  const out: Record<string, string> = {};
  for (const m of body.matchAll(/--([\w-]+):\s*([^;]+);/g)) out[m[1]] = m[2].trim();
  return out;
}
const channels = (v: string): RGB => v.split(/\s+/).map(Number) as RGB;
const lum = ([r, g, b]: RGB) => {
  const f = (c: number) => {
    const s = c / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
};
const ratio = (a: RGB, b: RGB) => {
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};
const mix = (a: RGB, b: RGB, t: number): RGB => [0, 1, 2].map((i) => a[i] * (1 - t) + b[i] * t) as RGB;

const light = vars(block(/:root\s*\{([^}]*)\}/));
const dark = { ...light, ...vars(block(/:root\.dark\s*\{([^}]*)\}/)) };

for (const [name, v] of [
  ["light", light],
  ["dark", dark],
] as const) {
  describe(`contrast (${name})`, () => {
    const c = (k: string) => channels(v[`c-${k}`]);
    const alpha = Number(v["card-alpha"]);
    const backdrop = mix(c("canvas"), channels(v["glow-violet"]), 0.5);
    const cardWorst = mix(backdrop, c("surface"), alpha);
    const backs: [string, RGB][] = [
      ["surface", c("surface")],
      ["surface-2", c("surface-2")],
      ["card on worst-case backdrop", cardWorst],
    ];

    for (const ink of ["ink", "ink-2", "ink-3"]) {
      for (const [bn, b] of backs) {
        it(`${ink} on ${bn} >= 4.5`, () => expect(ratio(c(ink), b)).toBeGreaterThanOrEqual(4.5));
      }
    }
    it("on-primary on primary >= 4.5", () => expect(ratio(c("on-primary"), c("primary"))).toBeGreaterThanOrEqual(4.5));
    for (const t of ["primary", "success", "warning", "danger"]) {
      it(`${t} on surface >= 4.5`, () => expect(ratio(c(t), c("surface"))).toBeGreaterThanOrEqual(4.5));
      it(`${t} on card worst-case >= 4.5`, () => expect(ratio(c(t), cardWorst)).toBeGreaterThanOrEqual(4.5));
    }
    for (const t of ["success", "warning", "danger", "primary"]) {
      it(`${t} on ${t}-soft >= 4.5`, () => expect(ratio(c(t), c(`${t}-soft`))).toBeGreaterThanOrEqual(4.5));
    }
    for (const k of ["money", "operations", "quality", "people", "marketing", "other"]) {
      it(`cat-${k} on surface >= 3`, () => expect(ratio(c(`cat-${k}`), c("surface"))).toBeGreaterThanOrEqual(3));
    }
  });
}
