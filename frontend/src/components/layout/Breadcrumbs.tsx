import { Fragment } from "react";
import { Link, useLocation } from "react-router-dom";
import { ChevronRight } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { getDataset } from "../../lib/datasets";
import { useRecentRuns } from "../../lib/runs";

export const ROUTE_LABELS: Record<string, string> = {
  new: "New analysis",
  datasets: "Datasets",
  dashboard: "Dashboard",
  settings: "Settings and privacy",
  runs: "Runs",
  roles: "Roles",
  analyze: "Choose analyses",
};

interface Crumb {
  label: string;
  to: string;
}

export function Breadcrumbs() {
  const { pathname } = useLocation();
  const { data: runs } = useRecentRuns();
  const parts = pathname.split("/").filter(Boolean);
  const datasetId = parts[0] === "datasets" && parts[1] ? parts[1] : "";
  const { data: dataset } = useQuery({ queryKey: ["datasets", datasetId], queryFn: () => getDataset(datasetId), enabled: !!datasetId, staleTime: 60_000 });
  const crumbs: Crumb[] = [];
  let to = "";
  parts.forEach((part, i) => {
    to += `/${part}`;
    const prev = parts[i - 1];
    if (prev === "datasets" || prev === "runs") {
      const run = prev === "runs" ? runs?.find((r) => r.id === part) : undefined;
      crumbs.push({ label: run?.dataset_name ?? (prev === "datasets" ? dataset?.original_name : undefined) ?? "Details", to });
    } else {
      crumbs.push({ label: ROUTE_LABELS[part] ?? part, to });
    }
  });
  if (crumbs.length === 0) crumbs.push({ label: "AI Analytics", to: "/" });

  return (
    <nav aria-label="Breadcrumb" className="min-w-0">
      <ol className="flex min-w-0 items-center gap-1.5 text-sm">
        {crumbs.map((c, i) => {
          const last = i === crumbs.length - 1;
          const linkable = !last && i === 0 && c.to !== "/runs"; // only top-level pages are routes of their own
          return (
            <Fragment key={c.to}>
              {i > 0 && <ChevronRight className="h-3.5 w-3.5 shrink-0 text-ink-3" aria-hidden="true" />}
              <li className="min-w-0">
                {last ? (
                  <span aria-current="page" className="block truncate font-medium text-ink">
                    {c.label}
                  </span>
                ) : linkable ? (
                  <Link to={c.to} className="rounded text-ink-2 hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary">
                    {c.label}
                  </Link>
                ) : (
                  <span className="text-ink-2">{c.label}</span>
                )}
              </li>
            </Fragment>
          );
        })}
      </ol>
    </nav>
  );
}
