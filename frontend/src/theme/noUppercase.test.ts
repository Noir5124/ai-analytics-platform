import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

function walk(dir: string, out: string[] = []): string[] {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) walk(p, out);
    else if (p.endsWith(".tsx") && !/\.test\.tsx$/.test(p)) out.push(p);
  }
  return out;
}

describe("sentence case only", () => {
  it("no component uses the uppercase class", () => {
    const hits: string[] = [];
    for (const f of walk(join(__dirname, ".."))) {
      readFileSync(f, "utf8")
        .split("\n")
        .forEach((line, i) => {
          // the Tailwind class token, not the word in prose
          if (/(^|[\s"'`{:])uppercase(?=[\s"'`}]|$)/.test(line))
            hits.push(`${f}:${i + 1}: ${line.trim()}`);
        });
    }
    expect(hits).toEqual([]);
  });
});
