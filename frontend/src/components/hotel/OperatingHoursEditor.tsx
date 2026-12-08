import { Input } from '@/components/ui/input';
import { WEEKDAYS, type OperatingDayHours, type OperatingHoursMap } from '@/types/hotel';

interface OperatingHoursEditorProps {
  value: OperatingHoursMap;
  onChange: (next: OperatingHoursMap) => void;
  disabled?: boolean;
}

export function OperatingHoursEditor({ value, onChange, disabled }: OperatingHoursEditorProps) {
  const updateDay = (day: string, patch: Partial<OperatingDayHours>) => {
    const current = value[day] ?? { open: '07:30', close: '22:00', is_closed: false };
    onChange({
      ...value,
      [day]: { ...current, ...patch },
    });
  };

  return (
    <div className="space-y-2">
      {WEEKDAYS.map((day) => {
        const entry = value[day] ?? { open: '07:30', close: '22:00', is_closed: false };
        return (
          <div
            key={day}
            className="grid grid-cols-1 sm:grid-cols-4 items-center gap-2 p-2.5 rounded-lg border bg-muted/20 text-xs"
          >
            <span className="font-semibold capitalize">{day}</span>
            <label className="flex items-center gap-2 text-muted-foreground cursor-pointer">
              <input
                type="checkbox"
                checked={entry.is_closed}
                disabled={disabled}
                onChange={(e) => updateDay(day, { is_closed: e.target.checked })}
                className="rounded border-input"
              />
              <span>Closed</span>
            </label>
            <div className="flex items-center gap-1.5">
              <span className="text-muted-foreground">Open</span>
              <Input
                type="time"
                aria-label={`${day} open`}
                value={entry.open}
                disabled={disabled || entry.is_closed}
                onChange={(e) => updateDay(day, { open: e.target.value })}
                className="h-8 text-xs"
              />
            </div>
            <div className="flex items-center gap-1.5">
              <span className="text-muted-foreground">Close</span>
              <Input
                type="time"
                aria-label={`${day} close`}
                value={entry.close}
                disabled={disabled || entry.is_closed}
                onChange={(e) => updateDay(day, { close: e.target.value })}
                className="h-8 text-xs"
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}
