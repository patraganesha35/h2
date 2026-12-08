export interface BarChartDatum {
  label: string;
  primary: number;
  secondary?: number;
  tertiary?: number;
}

interface SimpleBarChartProps {
  title: string;
  data: BarChartDatum[];
  primaryLabel: string;
  secondaryLabel?: string;
  tertiaryLabel?: string;
  emptyText?: string;
}

export function SimpleBarChart({
  title,
  data,
  primaryLabel,
  secondaryLabel,
  tertiaryLabel,
  emptyText = 'No chart data available yet.',
}: SimpleBarChartProps) {
  if (!data || data.length === 0) {
    return (
      <div className="p-6 rounded-xl border text-center text-xs text-muted-foreground">
        {emptyText}
      </div>
    );
  }

  const maxVal = Math.max(
    1,
    ...data.flatMap((d) => [d.primary, d.secondary ?? 0, d.tertiary ?? 0])
  );

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm font-semibold">{title}</p>
        <div className="flex flex-wrap items-center gap-3 text-[11px] text-muted-foreground">
          <span className="flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm bg-primary inline-block" />
            {primaryLabel}
          </span>
          {secondaryLabel && (
            <span className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm bg-emerald-500 inline-block" />
              {secondaryLabel}
            </span>
          )}
          {tertiaryLabel && (
            <span className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm bg-amber-500 inline-block" />
              {tertiaryLabel}
            </span>
          )}
        </div>
      </div>

      <div className="grid gap-2 items-end h-44 pt-4 px-2 pb-1 rounded-lg border bg-muted/10"
        style={{ gridTemplateColumns: `repeat(${data.length}, minmax(0, 1fr))` }}
      >
        {data.map((item) => {
          const pPct = Math.round((item.primary / maxVal) * 100);
          const sPct = item.secondary !== undefined ? Math.round((item.secondary / maxVal) * 100) : 0;
          const tPct = item.tertiary !== undefined ? Math.round((item.tertiary / maxVal) * 100) : 0;
          return (
            <div key={item.label} className="flex flex-col items-center h-full justify-end gap-1">
              <div className="flex items-end justify-center gap-1 w-full h-32">
                <div
                  title={`${primaryLabel}: ${item.primary}`}
                  style={{ height: `${Math.max(4, pPct)}%` }}
                  className="w-3 sm:w-4 rounded-t bg-primary/80 transition-all"
                />
                {secondaryLabel && (
                  <div
                    title={`${secondaryLabel}: ${item.secondary ?? 0}`}
                    style={{ height: `${Math.max(4, sPct)}%` }}
                    className="w-3 sm:w-4 rounded-t bg-emerald-500/85 transition-all"
                  />
                )}
                {tertiaryLabel && (
                  <div
                    title={`${tertiaryLabel}: ${item.tertiary ?? 0}`}
                    style={{ height: `${Math.max(4, tPct)}%` }}
                    className="w-3 sm:w-4 rounded-t bg-amber-500/85 transition-all"
                  />
                )}
              </div>
              <span className="text-[10px] font-mono text-muted-foreground truncate max-w-full">
                {item.label}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
