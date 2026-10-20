import type { ButtonHTMLAttributes } from "react";

type Variant = "primary" | "secondary" | "ghost" | "danger";

const variants: Record<Variant, string> = {
  primary: "bg-primary text-white hover:bg-primary-600 focus-visible:ring-primary-300",
  secondary: "border border-frost bg-white text-primary-700 hover:bg-frost-light focus-visible:ring-primary-200",
  ghost: "text-primary-700 hover:bg-frost-light focus-visible:ring-primary-200",
  danger: "bg-danger text-white hover:opacity-90 focus-visible:ring-danger",
};

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
}

export function Button({ variant = "primary", className = "", type = "button", ...rest }: ButtonProps) {
  return (
    <button
      type={type}
      className={`inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 disabled:cursor-not-allowed disabled:bg-muted-100 disabled:text-muted ${variants[variant]} ${className}`}
      {...rest}
    />
  );
}
