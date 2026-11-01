export function Skeleton({ className = "" }: { className?: string }) {
  return <div aria-hidden="true" className={`rounded-lg bg-surface-3 motion-safe:animate-pulse ${className}`} />;
}
