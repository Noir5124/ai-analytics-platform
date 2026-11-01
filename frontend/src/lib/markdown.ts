/**
 * A deliberately small, safe markdown subset for assistant replies.
 * Pure functions, no DOM, no HTML output: callers build React elements from the tokens.
 * Supported: paragraphs, soft line breaks, bullet and numbered lists, **strong**, *em*, `code`,
 * and "# heading" (as a strong paragraph). Everything else (HTML, links, images, tables, quotes,
 * nested lists) stays literal text.
 */
export type Inline =
  | { t: "text"; v: string }
  | { t: "strong"; c: Inline[] }
  | { t: "em"; c: Inline[] }
  | { t: "code"; v: string }
  | { t: "br" };

export type Block =
  | { t: "p"; c: Inline[] }
  | { t: "ul"; items: Inline[][] }
  | { t: "ol"; start: number; items: Inline[][] };

const isSpace = (ch: string | undefined) => ch === undefined || ch === " " || ch === "\t" || ch === "\n";
const isWord = (ch: string | undefined) => ch !== undefined && /[\p{L}\p{N}]/u.test(ch);

/** Index of the closing marker for an opener at `from` (just after the opener), or -1. */
function findCloser(src: string, from: number, marker: string): number {
  let i = from;
  while ((i = src.indexOf(marker, i)) !== -1) {
    const before = src[i - 1];
    const after = src[i + marker.length];
    const single = marker.length === 1;
    // A single marker must not be half of a doubled one (so "*a **b** c*" pairs the outer ones).
    if (single && (after === marker || before === marker)) {
      i += 1;
      while (src[i] === marker) i += 1;
      continue;
    }
    const closesAfterText = i > from && !isSpace(before);
    const wordOk = marker[0] !== "_" || !isWord(after);
    if (closesAfterText && wordOk) return i;
    i += marker.length;
  }
  return -1;
}

function parseInlineAt(src: string, depth: number): Inline[] {
  const out: Inline[] = [];
  let buf = "";
  // Markers already known to have no closer further on (keeps hostile input linear).
  const noCloser = new Set<string>();
  const flush = () => {
    if (buf) out.push({ t: "text", v: buf });
    buf = "";
  };
  let i = 0;
  while (i < src.length) {
    const ch = src[i];
    if (ch === "`") {
      const end = noCloser.has("`") ? -1 : src.indexOf("`", i + 1);
      if (end > i + 1) {
        flush();
        out.push({ t: "code", v: src.slice(i + 1, end) });
        i = end + 1;
        continue;
      }
      noCloser.add("`");
      buf += ch;
      i += 1;
      continue;
    }
    if (ch === "*" || ch === "_") {
      const double = src[i + 1] === ch;
      const marker = double ? ch + ch : ch;
      const after = src[i + marker.length];
      const openOk = !isSpace(after) && (ch === "*" || !isWord(src[i - 1]));
      const nestOk = depth < 2;
      if (openOk && nestOk && !noCloser.has(marker)) {
        const end = findCloser(src, i + marker.length, marker);
        if (end !== -1) {
          flush();
          const inner = parseInlineAt(src.slice(i + marker.length, end), depth + 1);
          out.push({ t: double ? "strong" : "em", c: inner });
          i = end + marker.length;
          continue;
        }
        noCloser.add(marker);
      }
      // Literal: consume the whole run of markers so "**" is not retried as "*".
      let j = i;
      while (src[j] === ch) j += 1;
      buf += src.slice(i, j);
      i = j;
      continue;
    }
    buf += ch;
    i += 1;
  }
  flush();
  return out;
}

export function parseInline(src: string): Inline[] {
  return parseInlineAt(src, 0);
}

const BULLET = /^[*+-] (.*)$/;
const ORDERED = /^(\d{1,9})\. (.*)$/;
const HEADING = /^#{1,6} +(.*)$/;

export function parseMarkdown(src: string): Block[] {
  const lines = src.replace(/\r\n?/g, "\n").split("\n");
  const blocks: Block[] = [];
  let para: string[] = [];

  const flushPara = () => {
    if (para.length === 0) return;
    const c: Inline[] = [];
    para.forEach((line, k) => {
      if (k > 0) c.push({ t: "br" });
      c.push(...parseInline(line));
    });
    blocks.push({ t: "p", c });
    para = [];
  };

  for (const line of lines) {
    if (line.trim() === "") {
      flushPara();
      continue;
    }
    const bullet = BULLET.exec(line);
    const ordered = bullet ? null : ORDERED.exec(line);
    if (bullet || ordered) {
      flushPara();
      const item = parseInline(bullet ? bullet[1] : (ordered as RegExpExecArray)[2]);
      const last = blocks[blocks.length - 1];
      if (bullet && last?.t === "ul") last.items.push(item);
      else if (ordered && last?.t === "ol") last.items.push(item);
      else if (bullet) blocks.push({ t: "ul", items: [item] });
      else blocks.push({ t: "ol", start: Number((ordered as RegExpExecArray)[1]), items: [item] });
      continue;
    }
    const heading = HEADING.exec(line);
    if (heading) {
      flushPara();
      blocks.push({ t: "p", c: [{ t: "strong", c: parseInline(heading[1]) }] });
      continue;
    }
    // A plain line after a list starts a new paragraph (never appended to the list).
    para.push(line);
  }
  flushPara();
  return blocks;
}
