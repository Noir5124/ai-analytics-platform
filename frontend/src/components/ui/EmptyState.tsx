import type { ReactNode } from "react";

interface EmptyStateProps {
  icon?: ReactNode;
  title: string;
  description?: string;
  action?: ReactNode;
}

export function EmptyState({ icon, title, description, action }: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 rounded-xl border border-dashed border-frost-dark bg-frost-light/40 px-6 py-12 text-center">
      {icon && <div className="text-primary-400">{icon}</div>}
      <h3 className="text-base font-semibold text-primary-900">{title}</h3>
      {description && <p className="max-w-sm text-sm text-muted-700">{description}</p>}
      {action}
    </div>
  );
}
