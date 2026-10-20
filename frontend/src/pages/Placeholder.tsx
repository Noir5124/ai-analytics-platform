import { EmptyState } from "../components/ui/EmptyState";

export function Placeholder({ title }: { title: string }) {
  return <EmptyState title={title} description="This page is coming soon." />;
}
