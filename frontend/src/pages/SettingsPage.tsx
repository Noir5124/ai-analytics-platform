import { Monitor, Moon, ShieldCheck, Sun } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthProvider";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { ConfirmDialog } from "../components/ui/ConfirmDialog";
import { Input } from "../components/ui/Input";
import { PageHeader } from "../components/ui/PageHeader";
import { SegmentedControl } from "../components/ui/SegmentedControl";
import { useToast } from "../components/ui/Toast";
import { ApiError } from "../lib/api";
import { deleteAccount, deleteAllDatasets } from "../lib/datasets";
import { useTheme } from "../theme/ThemeProvider";

export default function SettingsPage() {
  const { logout } = useAuth();
  const navigate = useNavigate();
  const { toast } = useToast();
  const { choice, setChoice } = useTheme();
  const [dialog, setDialog] = useState<"data" | "account" | null>(null);
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const close = () => {
    setDialog(null);
    setPassword("");
    setError(null);
  };

  const wipeData = async () => {
    setBusy(true);
    try {
      await deleteAllDatasets();
      toast("All your datasets were deleted", "success");
      close();
    } catch {
      toast("Couldn't delete your data", "danger");
    } finally {
      setBusy(false);
    }
  };

  const removeAccount = async () => {
    setBusy(true);
    setError(null);
    try {
      await deleteAccount(password);
    } catch (err) {
      setError(
        err instanceof ApiError && err.code === "invalid_credentials"
          ? "Incorrect password"
          : "Couldn't delete your account. Please try again.",
      );
      setBusy(false);
      return;
    }
    // Account is gone server-side; clear the local session and leave.
    try {
      await logout();
    } catch {
      // Expected to fail (account no longer exists); local state is cleared regardless.
    }
    navigate("/login", { replace: true });
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <PageHeader title="Settings and privacy" description="Appearance, how your data is handled, and account removal." />

      <Card className="space-y-3">
        <div>
          <h2 className="text-base font-semibold text-ink">Appearance</h2>
          <p className="text-[13px] text-ink-2">System follows your device setting.</p>
        </div>
        <SegmentedControl
          label="Theme"
          value={choice}
          onChange={setChoice}
          options={[
            { value: "system", label: "System", icon: Monitor },
            { value: "light", label: "Light", icon: Sun },
            { value: "dark", label: "Dark", icon: Moon },
          ]}
        />
      </Card>

      <Card className="flex gap-3">
        <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-primary" aria-hidden="true" />
        <div className="space-y-1">
          <h2 className="text-base font-semibold text-ink">How we handle your data</h2>
          <p className="text-sm text-ink-2">
            Uploaded files are encrypted at rest and only you can access them. The AI assistant never sees your raw
            rows; it only receives aggregated, computed results.
          </p>
        </div>
      </Card>

      <hr className="border-line" />

      <Card className="space-y-4">
        <h2 className="text-base font-semibold text-danger">Danger zone</h2>
        <div className="flex items-center justify-between gap-4">
          <div>
            <p className="text-sm font-medium text-ink">Delete all my data</p>
            <p className="text-xs text-ink-2">Permanently removes every dataset you have uploaded.</p>
          </div>
          <Button variant="danger" onClick={() => setDialog("data")}>
            Delete all my data
          </Button>
        </div>
        <div className="flex items-center justify-between gap-4 border-t border-line pt-4">
          <div>
            <p className="text-sm font-medium text-ink">Delete account</p>
            <p className="text-xs text-ink-2">Removes your account and all associated data.</p>
          </div>
          <Button variant="danger" onClick={() => setDialog("account")}>
            Delete account
          </Button>
        </div>
      </Card>

      <ConfirmDialog
        open={dialog === "data"}
        title="Delete all your data?"
        description="Every uploaded dataset and its stored file will be permanently deleted. This cannot be undone."
        confirmLabel="Delete everything"
        danger
        busy={busy}
        onConfirm={wipeData}
        onCancel={close}
      />
      <ConfirmDialog
        open={dialog === "account"}
        title="Delete your account?"
        description="Your account and all of your data will be permanently deleted. Enter your password to confirm."
        confirmLabel="Delete account"
        danger
        busy={busy}
        confirmDisabled={password.length === 0}
        onConfirm={removeAccount}
        onCancel={close}
      >
        <Input
          label="Password"
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          error={error ?? undefined}
        />
      </ConfirmDialog>
    </div>
  );
}
