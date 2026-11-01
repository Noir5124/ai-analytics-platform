import type { ButtonHTMLAttributes } from "react";

type Variant = "primary" | "secondary" | "ghost" | "danger";

const variants: Record<Variant, string> = {
  primary: "bg-primary text-on-primary hover:bg-primary-hover focus-visible:ring-primary",
  secondary: "border border-line bg-surface text-primary hover:bg-surface-2 focus-visible:ring-primary",
  ghost: "text-primary hover:bg-surface-2 focus-visible:ring-primary",
  danger: "bg-danger text-on-primary hover:opacity-90 focus-visible:ring-danger",
};

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
}

export function Button({ variant = "primary", className = "", type = "button", ...rest }: ButtonProps) {
  return (
    <button
      type={type}
      className={`inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 disabled:cursor-not-allowed disabled:bg-surface-2 disabled:text-ink-3 ${variants[variant]} ${className}`}
      {...rest}
    />
  );
}
