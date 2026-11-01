import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const LEGACY =
  /\b(bg-white|border-frost|bg-frost|text-muted|bg-muted|border-muted|text-primary-\d|bg-primary-\d|border-primary-\d|ring-primary-\d)/;

function walk(dir: string, out: string[] = []): string[] {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) walk(p, out);
    else if (p.endsWith(".tsx") && !/\.test\.tsx$/.test(p)) out.push(p);
  }
  return out;
}

describe("legacy colour classes", () => {
  it("none remain in src", () => {
    const hits: string[] = [];
    for (const f of walk(join(__dirname, ".."))) {
      readFileSync(f, "utf8")
        .split("\n")
        .forEach((line, i) => {
          if (LEGACY.test(line)) hits.push(`${f}:${i + 1}: ${line.trim()}`);
        });
    }
    expect(hits).toEqual([]);
  });
});
