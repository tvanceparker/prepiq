import { Button, Field, SelectField } from '../../../../ui/controls';
import { workspaceStyles as s } from '../../../../ui/workspace';
import { formatOrderDateLabel } from '../purchaseOrderPresentation';

export default function POSupplierConfig({
  useCachedForecast,
  setUseCachedForecast,
  horizonDays,
  setHorizonDays,
  lastEodDate,
  onGenerate,
  onGenerateFresh,
  isGenerating,
}: {
  useCachedForecast: boolean;
  setUseCachedForecast: (value: boolean) => void;
  horizonDays: number;
  setHorizonDays: (value: number) => void;
  lastEodDate: string | null | undefined;
  onGenerate: () => void;
  onGenerateFresh: () => void;
  isGenerating: boolean;
}) {
  return (
    <div className={s.stack}>
      <div className={s.formGrid}>
        <SelectField
          label="Forecast source"
          value={useCachedForecast ? 'eod' : 'fresh'}
          onChange={value => setUseCachedForecast(value === 'eod')}
          disabled={isGenerating}
          options={[
            { id: 'eod', label: 'Last EOD forecast' },
            { id: 'fresh', label: 'Fresh forecast preview' },
          ]}
          help={
            lastEodDate
              ? `Last finalized EOD: ${formatOrderDateLabel(lastEodDate)}`
              : 'No finalized EOD date is available.'
          }
        />
        <Field
          label="Planning horizon (days)"
          type="number"
          min="1"
          max="14"
          step="1"
          value={horizonDays}
          onChange={event =>
            setHorizonDays(Math.max(1, Math.min(14, Math.floor(Number(event.target.value)) || 1)))
          }
          disabled={isGenerating}
          help="Between 1 and 14 days."
        />
      </div>
      <div className={s.actions}>
        <Button variant="primary" pending={isGenerating} onPress={onGenerate}>
          {isGenerating
            ? 'Generating suggestions…'
            : useCachedForecast
              ? 'Generate cached suggestions'
              : 'Generate fresh suggestions'}
        </Button>
        {useCachedForecast && (
          <Button onPress={onGenerateFresh} isDisabled={isGenerating}>
            Run fresh preview
          </Button>
        )}
      </div>
      {isGenerating && (
        <p role="status" className={s.muted}>
          Calculating demand and supplier recommendations. This may take a moment.
        </p>
      )}
    </div>
  );
}
