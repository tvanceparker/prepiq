import { useState, type FormEvent } from 'react';
import type { RestaurantSettings } from '../../../interfaces/settings';
import { Button, Checkbox, Field, ModalDialog, Notice, SelectField } from '../../../ui/controls';
import { workspaceStyles as s } from '../../../ui/workspace';
import TagInput from '../../../components/TagInput';
import { getErrorMessage } from '../../../utils/errors';
export default function RestaurantDialog({
  initial,
  full,
  onSave,
  onClose,
}: {
  initial: RestaurantSettings;
  full: boolean;
  onSave: (data: Partial<RestaurantSettings>) => Promise<RestaurantSettings>;
  onClose: () => void;
}) {
  const [form, setForm] = useState(initial),
    [busy, setBusy] = useState(false),
    [error, setError] = useState('');
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError('');
    try {
      new Intl.DateTimeFormat('en', { timeZone: form.timezone || '' });
    } catch {
      setError('Enter a valid IANA timezone, such as America/Boise.');
      return;
    }
    setBusy(true);
    try {
      await onSave({
        forecast_length: form.forecast_length,
        timezone: form.timezone,
        eod_run_when_closed: form.eod_run_when_closed,
        eod_run_after_close_mins: form.eod_run_after_close_mins,
        sales_channels: form.sales_channels || [],
        ...(full ? { inventory_deduction_mode: form.inventory_deduction_mode } : {}),
      });
      onClose();
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <ModalDialog
      open
      onClose={onClose}
      title="Edit restaurant settings"
      pending={busy}
      actions={
        <>
          <Button onPress={onClose} isDisabled={busy}>
            Cancel
          </Button>
          <Button variant="primary" type="submit" form="restaurant-form" pending={busy}>
            Save settings
          </Button>
        </>
      }
    >
      <form id="restaurant-form" className={s.stack} onSubmit={event => void submit(event)}>
        <SelectField
          label="Forecast length"
          value={String(form.forecast_length)}
          options={[3, 7, 14, 30].map(value => ({ id: String(value), label: `${value} days` }))}
          onChange={value => setForm({ ...form, forecast_length: Number(value) })}
          disabled={busy}
        />
        <Field
          label="Timezone"
          required
          value={form.timezone || ''}
          help="Use an IANA name, such as America/Boise."
          onChange={e => setForm({ ...form, timezone: e.target.value })}
          disabled={busy}
        />
        <Checkbox selected={form.eod_run_when_closed} onChange={() => {}} disabled>
          Run EOD on closed days
        </Checkbox>
        <Field
          label="EOD minutes after close"
          type="number"
          min={0}
          step={1}
          required
          value={form.eod_run_after_close_mins}
          onChange={e => setForm({ ...form, eod_run_after_close_mins: Number(e.target.value) })}
          disabled={busy}
        />
        {full && (
          <SelectField
            label="Inventory deduction"
            value={form.inventory_deduction_mode}
            options={[
              { id: 'eod', label: 'End of day' },
              { id: 'real_time', label: 'Real time' },
            ]}
            onChange={value =>
              setForm({ ...form, inventory_deduction_mode: value === 'real_time' ? value : 'eod' })
            }
            disabled={busy}
          />
        )}
        <TagInput
          disabled={busy}
          value={form.sales_channels || []}
          onChange={sales_channels => setForm({ ...form, sales_channels })}
          placeholder="Add a sales channel"
        />
        {error && <Notice tone="error">{error}</Notice>}
      </form>
    </ModalDialog>
  );
}
