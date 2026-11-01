import type { ReactNode } from "react";
import { BarChart3 } from "lucide-react";
import { Card } from "../components/ui/Card";

export function AuthLayout({ title, subtitle, children }: { title: string; subtitle: string; children: ReactNode }) {
  return (
    <main className="flex min-h-screen items-center justify-center p-4 font-sans">
      <div className="w-full max-w-md space-y-6">
        <div className="flex flex-col items-center gap-3 text-center">
          <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-primary text-on-primary shadow-sm">
            <BarChart3 className="h-6 w-6" aria-hidden="true" />
          </div>
          <p className="text-sm font-semibold tracking-tight text-ink">AI Analytics Platform</p>
        </div>
        <Card className="space-y-6 p-8">
          <div className="space-y-1">
            <h1 className="text-xl font-semibold tracking-tight text-ink">{title}</h1>
            <p className="text-sm text-ink-2">{subtitle}</p>
          </div>
          {children}
        </Card>
      </div>
    </main>
  );
}
