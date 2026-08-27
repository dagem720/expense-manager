export function StatCard({ label, value, sub }: { label: string; value: string | string[]; sub?: string }) {
  const values = Array.isArray(value) ? value : [value];

  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <p className="text-sm text-slate-500">{label}</p>
      {values.length <= 1 ? (
        <p className="mt-1 truncate text-xl font-semibold text-slate-900 sm:text-2xl">{values[0]}</p>
      ) : (
        <div className="mt-1 flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
          {values.map((v) => (
            <span key={v} className="truncate text-lg font-semibold text-slate-900 sm:text-xl">
              {v}
            </span>
          ))}
        </div>
      )}
      {sub && <p className="mt-0.5 truncate text-xs text-slate-500">{sub}</p>}
    </div>
  );
}
