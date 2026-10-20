import type { DatasetPreview } from "../lib/datasets";

export function DataPreviewTable({ preview, limit = 20 }: { preview: DatasetPreview; limit?: number }) {
  const rows = preview.rows.slice(0, limit);
  return (
    <div className="max-h-96 overflow-auto rounded-xl border border-frost">
      <table className="min-w-full text-left text-xs">
        <thead className="sticky top-0 bg-frost-light text-primary-800">
          <tr>
            {preview.columns.map((c) => (
              <th key={c} className="whitespace-nowrap border-b border-frost px-3 py-2 font-semibold">
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i} className="border-b border-frost last:border-0">
              {row.map((cell, j) => (
                <td key={j} className="whitespace-nowrap px-3 py-1.5 text-primary-900">
                  {cell === null || cell === undefined ? <span className="text-muted">—</span> : String(cell)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
