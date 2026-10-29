import { useMemo, useState } from 'react';
import { CalendarPlus, Pencil, RefreshCw } from 'lucide-react';
import type { ColumnDef } from '@tanstack/react-table';
import type { BatchRecipe, PrepScheduleRecord } from '../../interfaces/prep';
import { Badge, Button, Field, ModalDialog, Notice, SelectField, Toast } from '../../ui/controls';
import { DataTable } from '../../ui/DataTable';
import {
  EmptyState,
  Panel,
  Stat,
  Workspace,
  WorkspaceHeader,
  workspaceStyles as s,
} from '../../ui/workspace';
import { getErrorMessage } from '../../utils/errors';
import { usePrepScheduleWorkspace } from './hooks/usePrepScheduleWorkspace';
export default function PrepSchedule() {
  const data = usePrepScheduleWorkspace();
  const [createBatch, setCreateBatch] = useState<BatchRecipe | null>(null);
  const [createDate, setCreateDate] = useState('');
  const [quantity, setQuantity] = useState('');
  const [updatePrep, setUpdatePrep] = useState<PrepScheduleRecord | null>(null);
  const [status, setStatus] = useState<'in_progress' | 'completed'>('in_progress');
  const [time, setTime] = useState('');
  const [batchCount, setBatchCount] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState('');
  const batches = data.batches.data;
  const plan = data.recommendations.data;
  const openCreate = (
    batch: BatchRecipe,
    date = plan?.as_of_date || new Date().toLocaleDateString('en-CA'),
    amount = ''
  ) => {
    setError(null);
    setCreateBatch(batch);
    setCreateDate(date);
    setQuantity(amount);
  };
  const openUpdate = (prep: PrepScheduleRecord) => {
    setError(null);
    setUpdatePrep(prep);
    setStatus(prep.status === 'completed' ? 'completed' : 'in_progress');
    setTime(prep.actual_time == null ? '' : String(prep.actual_time));
    setBatchCount(prep.prep_batch_count == null ? '' : String(prep.prep_batch_count));
  };
  async function create() {
    if (!createBatch) return;
    setError(null);
    try {
      await data.create(createBatch.batch_recipe_id, createDate, quantity);
      setCreateBatch(null);
      setMessage('Prep schedule created.');
    } catch (error) {
      setError(getErrorMessage(error, 'Failed to create prep schedule.'));
    }
  }
  async function update() {
    if (!updatePrep) return;
    setError(null);
    try {
      await data.update(updatePrep.prep_id, status, time, batchCount);
      setUpdatePrep(null);
      setMessage('Prep schedule updated.');
    } catch (error) {
      setError(getErrorMessage(error, 'Failed to update prep schedule.'));
    }
  }
  const columns = useMemo<ColumnDef<PrepScheduleRecord, any>[]>(
    () => [
      {
        accessorKey: 'batch_recipe_name',
        header: 'Batch Recipe',
        cell: ({ getValue }) => getValue() || 'Unknown batch',
      },
      { accessorKey: 'prep_date', header: 'Prep Date' },
      {
        accessorKey: 'quantity_needed',
        header: 'Quantity Needed',
        cell: ({ row, getValue }) =>
          `${getValue()} ${batches.find(batch => batch.batch_recipe_id === row.original.batch_recipe_id)?.yield_unit || ''}`,
      },
      {
        accessorKey: 'quantity_prepped',
        header: 'Quantity Prepped',
        cell: ({ row, getValue }) =>
          `${getValue()} ${batches.find(batch => batch.batch_recipe_id === row.original.batch_recipe_id)?.yield_unit || ''}`,
      },
      {
        accessorKey: 'status',
        header: 'Status',
        cell: ({ getValue }) => (
          <Badge
            tone={
              getValue() === 'completed' ? 'success' : getValue() === 'cancelled' ? 'error' : 'info'
            }
          >
            {getValue()}
          </Badge>
        ),
      },
      {
        accessorKey: 'estimated_time',
        header: 'Estimated Time (min)',
        cell: ({ getValue }) => getValue() ?? '—',
      },
      {
        accessorKey: 'actual_time',
        header: 'Actual Time (min)',
        cell: ({ getValue }) => getValue() ?? '—',
      },
      {
        accessorKey: 'prep_batch_count',
        header: 'Batch Count',
        cell: ({ getValue }) => getValue() ?? '—',
      },
      {
        id: 'actions',
        header: 'Actions',
        enableSorting: false,
        cell: ({ row }) => (
          <Button
            size="small"
            isDisabled={data.pending}
            onPress={() => openUpdate(row.original)}
            aria-label={`Update ${row.original.batch_recipe_name || 'batch'} prep ${row.original.prep_id}`}
          >
            <Pencil aria-hidden="true" />
            Update
          </Button>
        ),
      },
    ],
    [batches, data.pending]
  );
  return (
    <Workspace>
      <WorkspaceHeader
        title="Prep Schedule"
        eyebrow="Production"
        description="Plan prepared stock from forecast demand and record completed production."
        actions={
          <Button onPress={() => void data.retry()}>
            <RefreshCw aria-hidden="true" />
            Refresh
          </Button>
        }
      />
      <div className={s.stats}>
        <Stat
          label="Scheduled"
          value={data.schedules.data.filter(item => item.status === 'scheduled').length}
        />
        <Stat
          label="In progress"
          value={data.schedules.data.filter(item => item.status === 'in_progress').length}
        />
        <Stat
          label="Completed"
          value={data.schedules.data.filter(item => item.status === 'completed').length}
        />
        <Stat label="Batch recipes" value={batches.length} />
      </div>
      <Panel
        title="Forecast prep plan"
        description="Usable stock and scheduled production are already included. Child batches appear before their parents."
      >
        <div className={s.stack}>
          {data.recommendations.isLoading && <Notice live>Loading prep recommendations…</Notice>}
          {data.recommendations.error ? (
            <Notice tone="warning">
              Prep recommendations could not load. Reconcile batch stock and retry.{' '}
              <Button onPress={() => void data.recommendations.refetch()}>
                Retry recommendations
              </Button>
            </Notice>
          ) : (
            <>
              {plan?.review_required && (
                <Notice tone="warning">
                  Review sales history, overdue prep or excess scheduled output before scheduling
                  from this plan.
                </Notice>
              )}
              {plan?.warnings?.map((warning, index) => (
                <Notice key={index} tone="warning">
                  {warning}
                </Notice>
              ))}
              {plan?.incomplete_preps?.map(item => (
                <Notice key={item.prep_id} tone="warning">
                  Prep #{item.prep_id}: {item.message}
                </Notice>
              ))}
              {!data.recommendations.isLoading && !plan?.batches?.length && (
                <p className={s.muted}>No current forecast prep plan. Run EOD to generate one.</p>
              )}
              {plan?.batches
                ?.filter(row => row.additional_quantity > 0)
                .map(row => {
                  const batch = batches.find(item => item.batch_recipe_id === row.batch_recipe_id);
                  return (
                    <div className={s.between} key={`${row.forecast_date}:${row.batch_recipe_id}`}>
                      <p>
                        <strong>
                          {row.forecast_date} · {batch?.name || `Batch #${row.batch_recipe_id}`}
                        </strong>
                        <br />
                        {Number(row.additional_quantity).toFixed(3)} {row.unit} additional ·{' '}
                        {Number(row.additional_batch_count).toFixed(3)} batches
                      </p>
                      <Button
                        isDisabled={
                          data.pending || !batch || plan.review_required || row.review_required
                        }
                        onPress={() =>
                          openCreate(batch, row.forecast_date, String(row.additional_quantity))
                        }
                      >
                        <CalendarPlus aria-hidden="true" />
                        Plan prep
                      </Button>
                    </div>
                  );
                })}
            </>
          )}
        </div>
      </Panel>
      <Panel title="Batch Recipes" description="Choose a batch to create a prep schedule.">
        <div className={s.grid}>
          {data.batches.loading && <Notice live>Loading batch recipes…</Notice>}
          {data.batches.error && (
            <Notice tone="error">
              Batch recipes could not load.{' '}
              <Button onPress={() => void data.batches.refetch()}>Retry batches</Button>
            </Notice>
          )}
          {batches.map(batch => (
            <button
              key={batch.batch_recipe_id}
              type="button"
              className={s.queueButton}
              disabled={data.pending || batch.is_active === false}
              onClick={() => openCreate(batch)}
            >
              <strong>{batch.name}</strong>
              <span className={s.muted}>{batch.description || 'No description'}</span>
              <span>
                Yield: {batch.yield_quantity ?? '—'} {batch.yield_unit} ·{' '}
                {batch.estimated_prep_time_minutes ?? '—'} min
              </span>
            </button>
          ))}
          {!data.batches.loading && !data.batches.error && !batches.length && (
            <EmptyState title="No batch recipes">
              Add a batch recipe before scheduling prep.
            </EmptyState>
          )}
        </div>
      </Panel>
      <Panel title="Current Prep Schedules" flush>
        {data.schedules.loading && <Notice live>Loading prep schedules…</Notice>}
        {data.schedules.error ? (
          <Notice tone="error">
            Schedules could not load.{' '}
            <Button onPress={() => void data.schedules.refetch()}>Retry schedules</Button>
          </Notice>
        ) : (
          <DataTable
            label="Prep schedules"
            data={data.schedules.data}
            columns={columns}
            getRowId={row => String(row.prep_id)}
            emptyMessage="No prep schedules found."
          />
        )}
      </Panel>
      <ModalDialog
        open={Boolean(createBatch)}
        onClose={() => setCreateBatch(null)}
        title="Create New Prep Schedule"
        pending={data.pending}
        actions={
          <>
            <Button isDisabled={data.pending} onPress={() => setCreateBatch(null)}>
              Cancel
            </Button>
            <Button variant="primary" pending={data.pending} onPress={() => void create()}>
              Create Prep Schedule
            </Button>
          </>
        }
      >
        <div className={s.stack}>
          {error && <Notice tone="error">{error}</Notice>}
          <p>
            <strong>{createBatch?.name}</strong> · Yield: {createBatch?.yield_quantity}{' '}
            {createBatch?.yield_unit}
          </p>
          <Field
            label="Prep Date"
            type="date"
            required
            value={createDate}
            disabled={data.pending}
            onChange={event => setCreateDate(event.target.value)}
          />
          <Field
            label={`Quantity Needed${createBatch?.yield_unit ? ` (${createBatch.yield_unit})` : ''}`}
            type="number"
            min="0"
            step="any"
            required
            value={quantity}
            disabled={data.pending}
            onChange={event => setQuantity(event.target.value)}
          />
        </div>
      </ModalDialog>
      <ModalDialog
        open={Boolean(updatePrep)}
        onClose={() => setUpdatePrep(null)}
        title="Update Prep Schedule"
        pending={data.pending}
        actions={
          <>
            <Button isDisabled={data.pending} onPress={() => setUpdatePrep(null)}>
              Cancel
            </Button>
            <Button variant="primary" pending={data.pending} onPress={() => void update()}>
              Update Prep Schedule
            </Button>
          </>
        }
      >
        <div className={s.stack}>
          {error && <Notice tone="error">{error}</Notice>}
          <p>{updatePrep?.batch_recipe_name}</p>
          <SelectField
            label="Status"
            value={status}
            onChange={value => setStatus(value as typeof status)}
            disabled={data.pending}
            options={[
              { id: 'in_progress', label: 'In Progress' },
              { id: 'completed', label: 'Completed' },
            ]}
          />
          {status === 'completed' && (
            <>
              <Notice>Completing prep consumes material stock and receives prepared output.</Notice>
              <Field
                label="Actual Prep Time (minutes)"
                type="number"
                min="0"
                step="any"
                required
                value={time}
                disabled={data.pending}
                onChange={event => setTime(event.target.value)}
              />
              <Field
                label="Completed Batch Count"
                type="number"
                min="0"
                step="any"
                required
                value={batchCount}
                disabled={data.pending}
                onChange={event => setBatchCount(event.target.value)}
              />
            </>
          )}
        </div>
      </ModalDialog>
      {message && <Toast message={message} tone="success" onClose={() => setMessage('')} />}
    </Workspace>
  );
}
