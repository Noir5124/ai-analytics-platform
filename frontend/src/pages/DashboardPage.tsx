import { LayoutDashboard } from "lucide-react";
import { Link } from "react-router-dom";
import { Button } from "../components/ui/Button";
import { EmptyState } from "../components/ui/EmptyState";

export default function DashboardPage() {
  return (
    <EmptyState
      icon={<LayoutDashboard className="h-10 w-10" aria-hidden="true" />}
      title="Run your first analysis"
      description="Upload a dataset and pick the analyses you want. Results will appear here."
      action={
        <Link to="/new">
          <Button>Start an analysis</Button>
        </Link>
      }
    />
  );
}
