import type { CSSProperties } from "react";
import { CircleAlert, CircleCheck, CircleX, Info } from "lucide-react";
import {
  answerSentence, answerTitle, MAX_DOTS, rangeWarning, reliability, timeAssumption, validationSentence, verdict,
} from "../../lib/answer";
import type { Verdict } from "../../lib/answer";
import type { PredictionPayload } from "../../lib/predictions";
import { Badge } from "../ui/Badge";
import { Card } from "../ui/Card";

const STYLE: Record<Verdict, { icon: typeof CircleCheck; tone: string; edge: string }> = {
  yes: { icon: CircleCheck, tone: "text-success", edge: "rgb(var(--c-success))" },
  caution: { icon: CircleAlert, tone: "text-warning", edge: "rgb(var(--c-warning))" },
  no: { icon: CircleX, tone: "text-danger", edge: "rgb(var(--c-danger))" },
};

const REASON_TONE = { danger: "font-medium text-danger", warning: "font-medium text-warning", neutral: "text-ink-2" } as const;

function Dots({ dots, label }: { dots: number; label: string }) {
  return (
    <span role="img" aria-label={`Reliability: ${label} (${dots} of ${MAX_DOTS})`} className="inline-flex items-center gap-1">
      {Array.from({ length: MAX_DOTS }, (_, i) => (
        <span key={i} className={`h-2.5 w-2.5 rounded-full ${i < dots ? "bg-primary" : "bg-surface-3"}`} />
      ))}
    </span>
  );
}

/** The first thing on the Predictions tab: can this target be predicted, how far off is it, and how much to trust that. */
export function AnswerCard({ prediction }: { prediction: PredictionPayload }) {
  const v = verdict(prediction);
  const { icon: Icon, tone, edge } = STYLE[v];
  const rel = reliability(prediction);
  const cautions = rel.reasons.filter((r) => r.tone !== "neutral"); // weak / too good: one alert, not one per reason
  const validation = validationSentence(prediction);
  const assumption = timeAssumption(prediction);
  const rangeNote = rangeWarning(prediction);
  return (
    <Card className="space-y-4" style={{ "--card-edge": edge } as CSSProperties} data-testid="answer-card" data-verdict={v}>
      <header className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex items-center gap-3">
          <Icon className={`mt-0.5 h-7 w-7 shrink-0 ${tone}`} aria-hidden="true" />
          <div className="self-center">
            <h2 className="text-sm font-semibold text-ink-2">{answerTitle(prediction)}</h2>
          </div>
        </div>
        <Badge tone="neutral">Estimate, not a guarantee</Badge>
      </header>

      <p data-testid="answer-sentence" className="text-xl font-semibold leading-snug text-ink">
        {answerSentence(prediction)}
      </p>

      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
        <span className="font-medium text-ink">Reliability</span>
        <Dots dots={rel.dots} label={rel.label} />
        <span data-testid="reliability-label" className="font-semibold text-ink">
          {rel.label}
        </span>
        {cautions.length > 0 && (
          <span role="alert" className={`text-xs ${REASON_TONE[cautions.some((r) => r.tone === "danger") ? "danger" : "warning"]}`}>
            {cautions.map((r) => r.text).join(" · ")}
          </span>
        )}
        {rel.reasons.filter((r) => r.tone === "neutral").map((r) => (
          <span key={r.text} className={`text-xs ${REASON_TONE[r.tone]}`}>
            {r.text}
          </span>
        ))}
      </div>

      <div className="space-y-1.5 text-sm text-ink-2">
        {validation && <p data-testid="validation-sentence">{validation}.</p>}
        {assumption && (
          <p data-testid="time-assumption" className="font-medium text-ink">
            {assumption}
          </p>
        )}
        {rangeNote && <p className="font-medium text-warning">{rangeNote}</p>}
        {prediction.model_in_use_note && (
          <p data-testid="model-in-use-note" className="flex items-start gap-1.5">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
            {prediction.model_in_use_note}
          </p>
        )}
      </div>
    </Card>
  );
}
