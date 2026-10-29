import { useManualEodRun } from '../hooks/useManualEodRun';
import { Panel, workspaceStyles as s } from '../../../ui/workspace';
import { Button, Checkbox, Field, Notice } from '../../../ui/controls';
import { getErrorMessage } from '../../../utils/errors';
export default function ManualEodRunCard() {
  const h = useManualEodRun();
  return (
    <Panel
      title="Manual End of Day Run"
      description="Run daily processing for a selected business date."
    >
      <div className={s.stack}>
        <Field
          label="EOD Business Date"
          type="date"
          required
          value={h.eodDate}
          disabled={h.pending}
          onChange={e => {
            h.setHasInitializedDate(true);
            h.setEodDate(e.target.value);
          }}
        />
        <p>Last completed EOD: {h.lastEodDate || 'No completed run recorded yet.'}</p>
        <Checkbox selected={h.forceRerun} onChange={h.setForceRerun} disabled={h.pending}>
          Force rerun this date
        </Checkbox>
        {h.forceRerun ? (
          <Notice tone="warning">
            This resets the selected date’s EOD ledger and rebuilds forecast, reorder and purchasing
            outputs. Use it for intentional historical repairs, then review those outputs in their
            original business-date context.
          </Notice>
        ) : h.selectedIsHistorical || h.isRerunDate ? (
          <Notice>
            The selected date already has processing history. A normal run keeps the existing stage
            guards; enable force only to intentionally rebuild it.
          </Notice>
        ) : (
          <Notice>This queues a normal manual EOD run in the background.</Notice>
        )}
        {h.error && <Notice tone="error">{getErrorMessage(h.error)}</Notice>}
        {h.launchSummary && (
          <Notice tone="success">
            {h.launchSummary.run_mode === 'force_rerun' ? 'Forced rerun' : 'EOD'} queued for{' '}
            {h.launchSummary.run_date}. Protections: {h.launchSummary.protections.join(', ')}.
          </Notice>
        )}
        <div>
          <Button
            variant={h.forceRerun ? 'danger' : 'primary'}
            pending={h.pending}
            isDisabled={!h.eodDate}
            onPress={() => void h.handleRun()}
          >
            {h.forceRerun ? 'Start Forced EOD Rerun' : 'Start Manual EOD'}
          </Button>
        </div>
      </div>
    </Panel>
  );
}
