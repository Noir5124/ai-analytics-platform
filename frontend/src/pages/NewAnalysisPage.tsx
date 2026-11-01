import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { FileDropzone } from "../components/FileDropzone";
import { NicheCards } from "../components/NicheCards";
import { ArrowLeft } from "lucide-react";
import { Button } from "../components/ui/Button";
import { PageHeader } from "../components/ui/PageHeader";
import { Card } from "../components/ui/Card";
import { nicheLabel, uploadDataset, uploadErrorMessage } from "../lib/datasets";

const STEPS = ["Niches", "Upload"];

function Stepper({ step }: { step: 1 | 2 }) {
  return (
    <ol aria-label="Progress" className="flex items-center gap-2">
      {STEPS.map((label, i) => {
        const n = i + 1;
        const active = n === step;
        return (
          <li key={label} aria-current={active ? "step" : undefined} className="flex items-center gap-2">
            {i > 0 && <span aria-hidden="true" className="h-px w-6 bg-line-strong" />}
            <span
              className={`flex h-5 w-5 items-center justify-center rounded-full text-xs font-medium tabular-nums ${
                active ? "bg-primary text-on-primary" : n < step ? "bg-primary-soft text-primary" : "bg-surface-3 text-ink-2"
              }`}
            >
              {n}
            </span>
            <span className={active ? "font-medium text-ink" : ""}>{label}</span>
          </li>
        );
      })}
    </ol>
  );
}

export default function NewAnalysisPage() {
  const navigate = useNavigate();
  const [niches, setNiches] = useState<string[]>([]);
  const [step, setStep] = useState<1 | 2>(1);
  const [progress, setProgress] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const uploading = progress !== null;

  const onFile = async (file: File) => {
    if (niches.length === 0) return;
    setError(null);
    setProgress(0);
    try {
      const ds = await uploadDataset(file, niches, setProgress);
      navigate(`/datasets/${ds.id}/roles`);
    } catch (err) {
      setError(uploadErrorMessage(err));
      setProgress(null);
    }
  };

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <PageHeader
        eyebrow={<Stepper step={step} />}
        title="New analysis"
        description={step === 1 ? "Choose your niches, then upload a dataset." : "Upload your dataset."}
      />

      {step === 1 ? (
        <Card className="space-y-5">
          <div>
            <h2 className="text-xl font-semibold text-ink">What kind of data is it?</h2>
            <p className="text-sm text-ink-2">Pick up to 3 niches — they decide which KPIs and analyses we offer.</p>
          </div>
          <NicheCards value={niches} onChange={setNiches} />
          <div className="flex justify-end">
            <Button disabled={niches.length === 0} onClick={() => setStep(2)}>
              Next
            </Button>
          </div>
        </Card>
      ) : (
        <Card className="space-y-5">
          <div className="flex items-start justify-between gap-4">
            <div>
              <h2 className="text-xl font-semibold text-ink">Upload a file</h2>
              <p className="text-sm text-ink-2">{niches.length > 1 ? "Niches" : "Niche"}: {niches.map(nicheLabel).join(" + ")}</p>
            </div>
            <Button variant="quiet" disabled={uploading} onClick={() => setStep(1)}>
              <ArrowLeft className="h-4 w-4" aria-hidden="true" />
              Change niches
            </Button>
          </div>
          <FileDropzone onFile={onFile} disabled={uploading} />
          {uploading && (
            <div className="space-y-1" aria-live="polite">
              <div
                role="progressbar"
                aria-label="Upload progress"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={progress}
                className="h-2 overflow-hidden rounded-full bg-surface-3"
              >
                <div className="h-full bg-primary transition-all" style={{ width: `${progress}%` }} />
              </div>
              <p className="text-xs text-ink-2">
                {progress < 100 ? `Uploading… ${progress}%` : "Analysing columns…"}
              </p>
            </div>
          )}
          {error && (
            <p role="alert" className="text-sm text-danger">
              {error}
            </p>
          )}
        </Card>
      )}
    </div>
  );
}
