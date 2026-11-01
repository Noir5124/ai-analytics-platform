import type { CSSProperties, HTMLAttributes } from "react";

export type CardAccent = "money" | "operations" | "quality" | "people" | "marketing" | "other" | "primary";

const PADDING = { md: "p-5", sm: "p-4", none: "" } as const;

interface CardProps extends HTMLAttributes<HTMLDivElement> {
  accent?: CardAccent;
  lift?: boolean;
  padding?: keyof typeof PADDING;
}

/** Translucent card with a 2px category top edge. `lift` is for cards that are links or buttons only. */
export function Card({ accent = "primary", lift = false, padding = "md", className = "", style, ...rest }: CardProps) {
  const edge = { "--card-edge": accent === "primary" ? "rgb(var(--c-primary))" : `var(--cat-${accent})` } as CSSProperties;
  return (
    <div
      data-accent={accent}
      className={`card rounded-xl ${PADDING[padding]} ${lift ? "card-lift" : ""} ${className}`}
      style={{ ...edge, ...style }}
      {...rest}
    />
  );
}
