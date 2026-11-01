import type { ChartSpec } from "../../lib/charts";
import { themeVar } from "../../lib/charts";

const FORMULA_START = /^[=+\-@\t\r]/;

/** One CSV field: leading = + - @ are neutralised (CSV/formula injection), and anything with , " or a newline is quoted. */
export function csvField(value: unknown): string {
  if (value === null || value === undefined) return "";
  let s = typeof value === "object" ? JSON.stringify(value) : String(value);
  if (typeof value === "string" && FORMULA_START.test(s)) s = `'${s}`;
  return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

/** The spec's data rows as CSV (columns in order of first appearance). */
export function specToCsv(spec: ChartSpec): string {
  const columns: string[] = [];
  for (const row of spec.data) for (const key of Object.keys(row)) if (!columns.includes(key)) columns.push(key);
  const lines = [columns.map(csvField).join(",")];
  for (const row of spec.data) lines.push(columns.map((c) => csvField(row[c])).join(","));
  return `${lines.join("\r\n")}\r\n`;
}

const slug = (s: string) => s.replace(/[^a-z0-9_-]+/gi, "_").replace(/^_+|_+$/g, "") || "chart";

function saveBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function downloadCsv(spec: ChartSpec) {
  saveBlob(new Blob([specToCsv(spec)], { type: "text/csv;charset=utf-8" }), `${slug(spec.id)}.csv`);
}

const TITLE_H = 36;

/** The resolved `surface` colour (a plain rgb() string), so exports have the same background as the card plot. */
export function surfaceColor(): string {
  if (typeof document === "undefined") return "#ffffff";
  const ch = getComputedStyle(document.documentElement).getPropertyValue("--c-surface").trim();
  return ch ? `rgb(${ch})` : "#ffffff";
}

/** Inserts a background rect behind everything in the (cloned) chart SVG. */
export function withBackground(svg: SVGSVGElement, fill: string, width: number, height: number): void {
  const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
  rect.setAttribute("x", "0");
  rect.setAttribute("y", "0");
  rect.setAttribute("width", String(width));
  rect.setAttribute("height", String(height));
  rect.setAttribute("fill", fill);
  svg.insertBefore(rect, svg.firstChild);
}

/** Serialises the chart's SVG, draws it on a surface-coloured canvas under its title, and downloads the PNG. */
export async function downloadPng(svg: SVGSVGElement, spec: ChartSpec, scale = 2): Promise<void> {
  const box = svg.getBoundingClientRect();
  const vb = svg.viewBox?.baseVal;
  const width = Math.round(box.width || vb?.width || 600);
  const height = Math.round(box.height || vb?.height || 300);
  const clone = svg.cloneNode(true) as SVGSVGElement;
  clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  clone.setAttribute("width", String(width));
  clone.setAttribute("height", String(height));
  withBackground(clone, surfaceColor(), width, height);
  const xml = new XMLSerializer().serializeToString(clone);
  const url = URL.createObjectURL(new Blob([xml], { type: "image/svg+xml;charset=utf-8" }));
  try {
    const img = await new Promise<HTMLImageElement>((resolve, reject) => {
      const el = new Image();
      el.onload = () => resolve(el);
      el.onerror = () => reject(new Error("Could not render chart image"));
      el.src = url;
    });
    const canvas = document.createElement("canvas");
    canvas.width = width * scale;
    canvas.height = (height + TITLE_H) * scale;
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("Canvas not supported");
    ctx.scale(scale, scale);
    ctx.fillStyle = surfaceColor();
    ctx.fillRect(0, 0, width, height + TITLE_H);
    ctx.fillStyle = themeVar("chart-ink");
    ctx.font = "600 14px Inter, system-ui, sans-serif";
    ctx.fillText(spec.title, 8, 22);
    ctx.drawImage(img, 0, TITLE_H, width, height);
    const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/png"));
    if (!blob) throw new Error("Could not create PNG");
    saveBlob(blob, `${slug(spec.id)}.png`);
  } finally {
    URL.revokeObjectURL(url);
  }
}
