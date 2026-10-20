const LABELS = ["Too weak", "Weak", "Fair", "Good", "Strong"] as const;
const BAR_COLORS = ["bg-danger", "bg-danger", "bg-warning", "bg-primary", "bg-success"] as const;

export type PasswordScore = 0 | 1 | 2 | 3 | 4;

/** Mirrors the backend policy: >= 10 chars and >= 2 character classes, else 0. */
export function scorePassword(pw: string): PasswordScore {
  const classes = [/[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9]/].filter((re) => re.test(pw)).length;
  if (pw.length < 10 || classes < 2) return 0;
  let score = classes - 1;
  if (pw.length >= 14) score += 1;
  return Math.min(score, 4) as PasswordScore;
}

export function PasswordStrength({ password }: { password: string }) {
  const score = scorePassword(password);
  const filled = password ? Math.max(score, 1) : 0;
  return (
    <div className="space-y-1" aria-live="polite">
      <div className="flex gap-1" aria-hidden="true">
        {[1, 2, 3, 4].map((seg) => (
          <div
            key={seg}
            className={`h-1.5 flex-1 rounded-full transition-colors ${seg <= filled ? BAR_COLORS[score] : "bg-frost"}`}
          />
        ))}
      </div>
      {password && (
        <p className="text-xs text-muted-700">
          Password strength: <span className="font-medium text-primary-800">{LABELS[score]}</span>
        </p>
      )}
    </div>
  );
}
