import { Fragment } from "react";
import { parseMarkdown } from "../../lib/markdown";
import type { Inline } from "../../lib/markdown";

function renderInline(nodes: Inline[]) {
  return nodes.map((n, i) => {
    switch (n.t) {
      case "text":
        return <Fragment key={i}>{n.v}</Fragment>;
      case "strong":
        return <strong key={i} className="font-semibold">{renderInline(n.c)}</strong>;
      case "em":
        return <em key={i}>{renderInline(n.c)}</em>;
      case "code":
        return <code key={i} className="rounded-md bg-surface-2 px-1 py-0.5 font-mono text-[0.875em] tabular-nums">{n.v}</code>;
      case "br":
        return <br key={i} />;
    }
  });
}

/** Renders the safe markdown subset as React elements built from parsed tokens only. */
export function Markdown({ text }: { text: string }) {
  return (
    <div className="space-y-3">
      {parseMarkdown(text).map((b, i) => {
        if (b.t === "p") return <p key={i}>{renderInline(b.c)}</p>;
        const items = b.items.map((it, k) => <li key={k}>{renderInline(it)}</li>);
        return b.t === "ul" ? (
          <ul key={i} className="list-disc space-y-1.5 pl-5 marker:text-ink-3">{items}</ul>
        ) : (
          <ol key={i} start={b.start} className="list-decimal space-y-1.5 pl-5 marker:text-ink-3">{items}</ol>
        );
      })}
    </div>
  );
}
