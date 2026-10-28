import { driverSentences } from "../../lib/answer";
import type { PredictionPayload } from "../../lib/predictions";
import { Card } from "../ui/Card";

/** What the prediction leans on most, one plain sentence per top input. */
export function DriverSentences({ prediction }: { prediction: PredictionPayload }) {
  const lines = driverSentences(prediction);
  if (lines.length === 0) return null;
  return (
    <Card className="space-y-2">
      <h3 className="text-sm font-semibold text-primary-900">What drives {prediction.target}</h3>
      <ul aria-label="Main drivers" className="space-y-1.5">
        {lines.map((line) => (
          <li key={line} className="flex items-start gap-2 text-sm text-primary-900">
            <span aria-hidden="true" className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-primary" />
            {line}
          </li>
        ))}
      </ul>
      <p className="text-xs text-muted-700">These are patterns in your data, not proven causes.</p>
    </Card>
  );
}
