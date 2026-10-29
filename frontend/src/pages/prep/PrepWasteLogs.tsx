import { useMemo, useState } from 'react';
import dayjs from 'dayjs';
import { Plus, RefreshCw } from 'lucide-react';
import type { ColumnDef } from '@tanstack/react-table';
import type { WasteLog } from '../../interfaces/prep';
import {
  Badge,
  Button,
  ComboBoxField,
  Field,
  ModalDialog,
  Notice,
  SelectField,
  TextareaField,
  Toast,
} from '../../ui/controls';
import { DataTable } from '../../ui/DataTable';
import { Panel, Stat, Workspace, WorkspaceHeader, workspaceStyles as s } from '../../ui/workspace';
import { getErrorMessage } from '../../utils/errors';
import { type WasteDraft } from './prepPayload';
import { useWasteLogs } from './hooks/useWasteLogs';
const blank = (): WasteDraft => ({
  item: null,
  quantity: '',
  unit: '',
  wasteType: 'waste',
  reason: 'manual_entry',
  notes: '',
});
const noLogs: WasteLog[] = [];
export default function PrepWasteLogs() {
  const [start, setStart] = useState('');
  const [end, setEnd] = useState('');
  const [type, setType] = useState('all');
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState(blank);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState('');
  const data = useWasteLogs({
    ...(start && { start_date: start }),
    ...(end && { end_date: end }),
    ...(type !== 'all' && { waste_type: type }),
  });
  const logs = data.logs.data ?? noLogs;
  const options = [
    ...data.ingredients.data.map(item => ({
      id: `ingredient:${item.ingredient_id}`,
      label: `${item.name} · Ingredient`,
      unit: item.unit,
    })),
    ...data.batches.data.map(item => ({
      id: `batch:${item.batch_recipe_id}`,
      label: `${item.name} · Prep batch`,
      unit: item.yield_unit,
    })),
  ];
  const columns = useMemo<ColumnDef<WasteLog, any>[]>(
    () => [
      {
        accessorKey: 'waste_date',
        header: 'Date',
        cell: ({ getValue }) => dayjs(getValue()).format('MMM D, YYYY'),
      },
      {
        id: 'item',
        header: 'Item',
        accessorFn: row => row.batch_recipe_name || row.ingredient_name,
      },
      {
        accessorKey: 'waste_type',
        header: 'Type',
        cell: ({ getValue }) => (
          <Badge tone={getValue() === 'spoilage' ? 'warning' : 'error'}>{getValue()}</Badge>
        ),
      },
      {
        accessorKey: 'quantity_wasted',
        header: 'Quantity',
        cell: ({ row, getValue }) => `${Number(getValue()).toFixed(2)} ${row.original.unit}`,
      },
      {
        accessorKey: 'reason',
        header: 'Reason',
        cell: ({ row, getValue }) => (
          <div>
            {getValue()}
            {row.original.notes && <p className={s.muted}>{row.original.notes}</p>}
          </div>
        ),
      },
      {
        accessorKey: 'cost_impact',
        header: 'Cost Impact',
        cell: ({ getValue }) => (getValue() == null ? '—' : `$${Number(getValue()).toFixed(2)}`),
      },
      {
        id: 'category',
        header: 'Category',
        accessorFn: row => (row.batch_recipe_id ? 'Prep' : 'Ingredient'),
        cell: ({ getValue }) => <Badge>{getValue()}</Badge>,
      },
      { accessorKey: 'lot_id', header: 'Lot', cell: ({ getValue }) => getValue() ?? '—' },
    ],
    []
  );
  async function submit() {
    setError(null);
    try {
      await data.submit(draft);
      setOpen(false);
      setDraft(blank());
      setMessage('Waste logged successfully.');
    } catch (error) {
      setError(getErrorMessage(error, 'Waste could not be logged. Retry this entry.'));
    }
  }
  const locked = data.pending || data.locked;
  return (
    <Workspace>
      <WorkspaceHeader
        title="Waste & Spoilage Logs"
        eyebrow="Inventory consumption"
        description="Record ingredient or prepared-stock waste with its physical quantity, reason and cost impact."
        actions={
          <>
            <Button onPress={() => void data.retry()}>
              <RefreshCw aria-hidden="true" />
              Refresh
            </Button>
            <Button
              variant="primary"
              onPress={() => {
                data.resetRequest();
                setDraft(blank());
                setError(null);
                setOpen(true);
              }}
            >
              <Plus aria-hidden="true" />
              Log Waste
            </Button>
          </>
        }
      />
      <div className={s.stats}>
        <Stat label="Waste records" value={logs.length} />
        <Stat
          label="Ingredient records"
          value={logs.filter(item => !item.batch_recipe_id).length}
        />
        <Stat label="Prep records" value={logs.filter(item => item.batch_recipe_id).length} />
        <Stat
          label="Known cost impact"
          value={`$${logs.reduce((sum, item) => sum + Number(item.cost_impact ?? 0), 0).toFixed(2)}`}
          detail="Records with an available cost"
        />
      </div>
      <Panel title="Filters">
        <div className={s.row}>
          <Field
            label="Start Date"
            type="date"
            value={start}
            onChange={event => setStart(event.target.value)}
          />
          <Field
            label="End Date"
            type="date"
            value={end}
            onChange={event => setEnd(event.target.value)}
          />
          <SelectField
            label="Waste Type"
            value={type}
            onChange={setType}
            options={[
              { id: 'all', label: 'All types' },
              { id: 'waste', label: 'Waste' },
              { id: 'spoilage', label: 'Spoilage' },
            ]}
          />
          <Button
            onPress={() => {
              setStart('');
              setEnd('');
              setType('all');
            }}
          >
            Clear Filters
          </Button>
        </div>
      </Panel>
      <Panel title="Waste records" flush>
        {data.logs.isLoading && <Notice live>Loading waste logs…</Notice>}
        {data.logs.error ? (
          <Notice tone="error">
            Waste logs could not load.{' '}
            <Button onPress={() => void data.logs.refetch()}>Retry logs</Button>
          </Notice>
        ) : (
          <DataTable
            label="Waste and spoilage logs"
            data={logs}
            columns={columns}
            getRowId={row => String(row.usage_id)}
            emptyMessage="No waste logs match your filters."
          />
        )}
      </Panel>
      <ModalDialog
        open={open}
        onClose={() => setOpen(false)}
        title="Log Waste / Spoilage"
        pending={data.pending}
        actions={
          <>
            <Button isDisabled={data.pending} onPress={() => setOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" pending={data.pending} onPress={() => void submit()}>
              {data.locked ? 'Retry Waste Entry' : 'Log Waste'}
            </Button>
          </>
        }
      >
        <div className={s.stack}>
          {error && <Notice tone="error">{error}</Notice>}
          {data.locked && !data.pending && (
            <Notice tone="warning">
              The result could not be confirmed. Retry the same entry with its original request
              identity to avoid a second deduction. Close this dialog only to abandon this entry.
            </Notice>
          )}
          {(data.ingredients.error || data.batches.error) && (
            <Notice tone="error">
              Some item options could not load.{' '}
              <Button onPress={() => void data.retry()}>Retry options</Button>
            </Notice>
          )}
          <ComboBoxField
            label="Ingredient or Prep Batch"
            value={draft.item}
            options={options}
            disabled={locked}
            onChange={item =>
              setDraft(value => ({
                ...value,
                item,
                unit: options.find(option => option.id === item)?.unit ?? '',
              }))
            }
          />
          <div className={s.formGrid}>
            <Field
              label="Quantity Wasted"
              type="number"
              min="0"
              step="any"
              required
              value={draft.quantity}
              disabled={locked}
              onChange={event => setDraft(value => ({ ...value, quantity: event.target.value }))}
            />
            <Field
              label="Unit"
              required
              value={draft.unit}
              disabled={locked}
              onChange={event => setDraft(value => ({ ...value, unit: event.target.value }))}
            />
          </div>
          <SelectField
            label="Waste Type"
            value={draft.wasteType}
            disabled={locked}
            onChange={wasteType => setDraft(value => ({ ...value, wasteType }))}
            options={[
              { id: 'waste', label: 'Waste' },
              { id: 'spoilage', label: 'Spoilage' },
            ]}
          />
          <SelectField
            label="Reason"
            value={draft.reason}
            disabled={locked}
            onChange={reason => setDraft(value => ({ ...value, reason }))}
            options={[
              { id: 'expired', label: 'Expired' },
              { id: 'damaged', label: 'Damaged' },
              { id: 'overproduction', label: 'Overproduction' },
              { id: 'prep_error', label: 'Prep Error' },
              { id: 'contamination', label: 'Contamination' },
              { id: 'manual_entry', label: 'Other / Manual Entry' },
            ]}
          />
          <TextareaField
            label="Notes"
            rows={3}
            value={draft.notes}
            disabled={locked}
            onChange={event => setDraft(value => ({ ...value, notes: event.target.value }))}
          />
        </div>
      </ModalDialog>
      {message && <Toast message={message} tone="success" onClose={() => setMessage('')} />}
    </Workspace>
  );
}
