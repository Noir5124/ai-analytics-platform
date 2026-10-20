import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { FileDropzone } from "../components/FileDropzone";
import { NicheCards } from "../components/NicheCards";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { nicheLabel, uploadDataset, uploadErrorMessage } from "../lib/datasets";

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
      <header>
        <h1 className="text-xl font-semibold text-primary-900">New analysis</h1>
        <p className="text-sm text-muted-700">
          Step {step} of 2 — {step === 1 ? "choose your niches" : "upload your dataset"}
        </p>
      </header>

      {step === 1 ? (
        <Card className="space-y-5">
          <div>
            <h2 className="text-base font-semibold text-primary-900">What kind of data is it?</h2>
            <p className="text-sm text-muted-700">Pick up to 3 niches — they decide which KPIs and analyses we offer.</p>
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
              <h2 className="text-base font-semibold text-primary-900">Upload a file</h2>
              <p className="text-sm text-muted-700">{niches.length > 1 ? "Niches" : "Niche"}: {niches.map(nicheLabel).join(" + ")}</p>
            </div>
            <Button variant="ghost" disabled={uploading} onClick={() => setStep(1)}>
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
                className="h-2 overflow-hidden rounded-full bg-frost"
              >
                <div className="h-full bg-primary transition-all" style={{ width: `${progress}%` }} />
              </div>
              <p className="text-xs text-muted-700">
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
