import { useMemo, useState } from 'react';
import dayjs from 'dayjs';
import { RefreshCw } from 'lucide-react';
import type { ColumnDef } from '@tanstack/react-table';
import type { PrepLog } from '../../interfaces/prep';
import { Badge, Button, Field, Notice, SelectField } from '../../ui/controls';
import { DataTable } from '../../ui/DataTable';
import { Panel, Stat, Workspace, WorkspaceHeader, workspaceStyles as s } from '../../ui/workspace';
import { usePrepLogs } from './hooks/usePrepLogs';
const noLogs: PrepLog[] = [];
export default function PrepLogs() {
  const [start, setStart] = useState('');
  const [end, setEnd] = useState('');
  const [status, setStatus] = useState('all');
  const [batch, setBatch] = useState('all');
  const data = usePrepLogs({
    ...(start && { start_date: start }),
    ...(end && { end_date: end }),
    ...(status !== 'all' && { status }),
    ...(batch !== 'all' && { batch_recipe_id: Number(batch) }),
  });
  const logs = data.logs.data ?? noLogs;
  const columns = useMemo<ColumnDef<PrepLog, any>[]>(
    () => [
      {
        accessorKey: 'prep_date',
        header: 'Prep Date',
        cell: ({ getValue }) => dayjs(getValue()).format('MMM D, YYYY'),
      },
      { accessorKey: 'batch_recipe_name', header: 'Batch Recipe' },
      {
        accessorKey: 'quantity_needed',
        header: 'Quantity Needed',
        cell: ({ row, getValue }) =>
          `${Number(getValue()).toFixed(2)} ${data.batches.data.find(item => item.batch_recipe_id === row.original.batch_recipe_id)?.yield_unit ?? ''}`,
      },
      {
        accessorKey: 'quantity_prepped',
        header: 'Quantity Prepped',
        cell: ({ row, getValue }) =>
          getValue() == null
            ? '—'
            : `${Number(getValue()).toFixed(2)} ${data.batches.data.find(item => item.batch_recipe_id === row.original.batch_recipe_id)?.yield_unit ?? ''}`,
      },
      {
        accessorKey: 'prep_batch_count',
        header: 'Batch Count',
        cell: ({ getValue }) => getValue() ?? '—',
      },
      {
        accessorKey: 'prep_time_minutes_estimated',
        header: 'Estimated Time (min)',
        cell: ({ getValue }) => getValue() ?? '—',
      },
      {
        accessorKey: 'prep_time_minutes_actual',
        header: 'Actual Time (min)',
        cell: ({ getValue }) => getValue() ?? '—',
      },
      {
        accessorKey: 'assigned_employee_name',
        header: 'Prepared By',
        cell: ({ getValue }) => getValue() || '—',
      },
      {
        accessorKey: 'expiry_date',
        header: 'Expiry Date',
        cell: ({ getValue }) =>
          getValue() ? (
            <Badge
              tone={
                dayjs(getValue()).isBefore(dayjs(), 'day')
                  ? 'error'
                  : dayjs(getValue()).diff(dayjs(), 'day') <= 3
                    ? 'warning'
                    : 'info'
              }
            >
              {dayjs(getValue()).format('MMM D, YYYY')}
            </Badge>
          ) : (
            '—'
          ),
      },
      {
        accessorKey: 'status',
        header: 'Status',
        cell: ({ getValue }) => (
          <Badge
            tone={
              getValue() === 'completed'
                ? 'success'
                : getValue() === 'cancelled'
                  ? 'error'
                  : getValue() === 'in_progress'
                    ? 'warning'
                    : 'info'
            }
          >
            {getValue()}
          </Badge>
        ),
      },
    ],
    [data.batches.data]
  );
  return (
    <Workspace>
      <WorkspaceHeader
        title="Prep Logs"
        eyebrow="Production history"
        description="Review completed, scheduled and in-progress prep, timing and expiry dates."
        actions={
          <Button onPress={() => void data.retry()}>
            <RefreshCw aria-hidden="true" />
            Refresh
          </Button>
        }
      />
      <div className={s.stats}>
        <Stat label="Prep records" value={logs.length} />
        <Stat label="Completed" value={logs.filter(item => item.status === 'completed').length} />
        <Stat
          label="In progress"
          value={logs.filter(item => item.status === 'in_progress').length}
        />
        <Stat
          label="Expired outputs"
          value={
            logs.filter(
              item => item.expiry_date && dayjs(item.expiry_date).isBefore(dayjs(), 'day')
            ).length
          }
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
            label="Status"
            value={status}
            onChange={setStatus}
            options={[
              { id: 'all', label: 'All statuses' },
              ...['scheduled', 'in_progress', 'completed', 'cancelled'].map(value => ({
                id: value,
                label: value.replaceAll('_', ' '),
              })),
            ]}
          />
          <SelectField
            label="Batch Recipe"
            value={batch}
            onChange={setBatch}
            options={[
              { id: 'all', label: 'All batches' },
              ...data.batches.data.map(item => ({
                id: String(item.batch_recipe_id),
                label: item.name,
              })),
            ]}
          />
          <Button
            onPress={() => {
              setStart('');
              setEnd('');
              setStatus('all');
              setBatch('all');
            }}
          >
            Clear Filters
          </Button>
        </div>
        {data.batches.error && (
          <Notice tone="error">
            Batch filter options could not load.{' '}
            <Button onPress={() => void data.batches.refetch()}>Retry options</Button>
          </Notice>
        )}
      </Panel>
      <Panel title="Prep records" flush>
        {data.logs.isLoading && <Notice live>Loading prep logs…</Notice>}
        {data.logs.error ? (
          <Notice tone="error">
            Prep logs could not load.{' '}
            <Button onPress={() => void data.logs.refetch()}>Retry logs</Button>
          </Notice>
        ) : (
          <DataTable
            label="Prep logs"
            data={logs}
            columns={columns}
            getRowId={row => String(row.prep_id)}
            emptyMessage="No prep logs match your filters."
          />
        )}
      </Panel>
    </Workspace>
  );
}
