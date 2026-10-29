import type { DateSelectorProps } from '../interfaces/ui';
import { Button, Field } from '../ui/controls';
import { workspaceStyles as s } from '../ui/workspace';

const formatDate = (date?: Date) =>
  date && Number.isFinite(date.getTime()) ? date.toISOString().slice(0, 10) : '';
const parseDate = (value: string) => new Date(`${value}T00:00:00.000Z`);
export default function DateSelector({
  label = 'Date range',
  startDate,
  endDate,
  onStartDateChange,
  onEndDateChange,
  mode = 'range',
  direction = 'forward',
  disableFuture = false,
  className = '',
}: DateSelectorProps) {
  const now = new Date();
  const today = new Date(Date.UTC(now.getFullYear(), now.getMonth(), now.getDate()));
  const preset = (days: number) => {
    const start = new Date(today),
      end = new Date(today);
    if (direction === 'forward') end.setUTCDate(end.getUTCDate() + days - 1);
    else start.setUTCDate(start.getUTCDate() - days + 1);
    onStartDateChange(start);
    onEndDateChange?.(end);
  };
  return (
    <section className={`${s.stack} ${className}`} aria-label={label}>
      <div className={mode === 'single' ? undefined : s.formGrid}>
        <Field
          label={mode === 'single' ? label : `${label}: start date`}
          type="date"
          value={formatDate(startDate)}
          max={disableFuture ? formatDate(today) : endDate ? formatDate(endDate) : undefined}
          onChange={event => {
            if (event.target.value) onStartDateChange(parseDate(event.target.value));
          }}
        />
        {mode !== 'single' && (
          <Field
            label={`${label}: end date`}
            type="date"
            value={formatDate(endDate || startDate)}
            min={formatDate(startDate)}
            max={disableFuture ? formatDate(today) : undefined}
            onChange={event => {
              if (event.target.value) onEndDateChange?.(parseDate(event.target.value));
            }}
          />
        )}
      </div>
      {mode !== 'single' && (
        <div className={s.actions} role="group" aria-label={`${label} presets`}>
          {[1, 3, 7, 14, 30].map(days => (
            <Button key={days} size="small" onPress={() => preset(days)}>
              {days === 1
                ? 'Today'
                : `${direction === 'forward' ? 'Next' : 'Previous'} ${days} days`}
            </Button>
          ))}
        </div>
      )}
    </section>
  );
}
