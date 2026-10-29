import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowDownLeft, ArrowUpRight, ClipboardList, RefreshCw } from 'lucide-react';
import { useStockMovements } from './hooks/useStockMovements';
import { DataTable, type ColumnDef } from '../../ui/DataTable';
import {
  Badge,
  Button,
  ComboBoxField,
  Field,
  ModalDialog,
  Notice,
  SelectField,
} from '../../ui/controls';
import { Panel, Stat, Workspace, WorkspaceHeader, workspaceStyles as s } from '../../ui/workspace';
import type { InventoryDiscrepancyHistoryItem, StockMovement } from '../../interfaces/inventory';

const day = (offset = 0) => new Date(Date.now() + offset * 86400000).toISOString().slice(0, 10);
const movementColumns: ColumnDef<StockMovement>[] = [
  {
    accessorKey: 'date',
    header: 'Date',
    cell: ({ getValue }) => new Date(String(getValue())).toLocaleDateString(),
  },
  {
    accessorKey: 'type',
    header: 'Type',
    cell: ({ row }) => (
      <Badge tone={row.original.quantity < 0 ? 'warning' : 'success'}>{row.original.type}</Badge>
    ),
  },
  { accessorKey: 'ingredient_name', header: 'Ingredient' },
  {
    accessorKey: 'quantity',
    header: 'Quantity',
    cell: ({ getValue }) => {
      const n = Number(getValue());
      return (
        <strong>
          {n > 0 ? '+' : ''}
          {n}
        </strong>
      );
    },
  },
  { accessorKey: 'unit', header: 'Unit', size: 100 },
  {
    accessorKey: 'source_or_destination',
    header: 'Source / destination',
    cell: ({ getValue }) => String(getValue() || '—'),
  },
  {
    accessorKey: 'lot_id',
    header: 'Lot',
    size: 100,
    cell: ({ getValue }) => (getValue() as number) ?? '—',
  },
  { accessorKey: 'notes', header: 'Notes', size: 280 },
  {
    accessorKey: 'running_balance',
    header: 'Running balance',
    cell: ({ getValue }) => (getValue() == null ? '—' : Number(getValue()).toFixed(2)),
  },
];
const historyColumns: ColumnDef<InventoryDiscrepancyHistoryItem>[] = [
  {
    accessorKey: 'last_updated',
    header: 'Updated',
    cell: ({ getValue }) => new Date(String(getValue())).toLocaleString(),
  },
  {
    accessorKey: 'status',
    header: 'Status',
    cell: ({ getValue }) => (
      <Badge
        tone={
          getValue() === 'Resolved'
            ? 'success'
            : getValue() === 'Acknowledged'
              ? 'warning'
              : 'error'
        }
      >
        {String(getValue())}
      </Badge>
    ),
  },
  {
    accessorKey: 'item_name',
    header: 'Item',
    cell: ({ row }) => (
      <div>
        <strong>{row.original.item_name || 'Unknown item'}</strong>
        <p className={s.muted}>
          {row.original.item_kind === 'batch' ? 'Batch recipe' : 'Ingredient'}
        </p>
      </div>
    ),
  },
  {
    accessorKey: 'shortfall_quantity',
    header: 'Shortfall',
    cell: ({ row }) => `${row.original.shortfall_quantity} ${row.original.unit || ''}`,
  },
  {
    accessorKey: 'current_quantity_on_hand',
    header: 'On hand',
    cell: ({ row }) => `${row.original.current_quantity_on_hand} ${row.original.unit || ''}`,
  },
  {
    accessorKey: 'required_quantity',
    header: 'Required',
    cell: ({ row }) => `${row.original.required_quantity} ${row.original.unit || ''}`,
  },
  {
    accessorKey: 'reference_type',
    header: 'Source',
    cell: ({ row }) =>
      row.original.reference_type
        ? `${row.original.reference_type}${row.original.reference_id ? ` #${row.original.reference_id}` : ''}`
        : '—',
  },
  { accessorKey: 'attempted_day', header: 'Attempted' },
  {
    accessorKey: 'date_resolved',
    header: 'Resolved',
    cell: ({ getValue }) => (getValue() ? new Date(String(getValue())).toLocaleString() : '—'),
  },
  { accessorKey: 'message', header: 'Details', size: 360 },
];

export default function StockMovements() {
  const navigate = useNavigate();
  const [startDate, setStartDate] = useState(() => day(-7));
  const [endDate, setEndDate] = useState(() => day());
  const [ingredientId, setIngredientId] = useState<string | null>(null);
  const stock = useStockMovements(
    startDate,
    endDate,
    ingredientId ? Number(ingredientId) : undefined
  );
  const [mode, setMode] = useState('movements');
  const [typeFilter, setTypeFilter] = useState('all');
  const [historyFilter, setHistoryFilter] = useState('all');
  const [adjustOpen, setAdjustOpen] = useState(false);
  const [adjustIngredientId, setAdjustIngredientId] = useState<string | null>(null);
  const options = stock.ingredientOptions.map(item => ({
    id: String(item.ingredient_id),
    label: item.ingredient_name,
  }));
  const movements = useMemo(
    () => stock.movements.filter(item => typeFilter === 'all' || item.type === typeFilter),
    [stock.movements, typeFilter]
  );
  const history = useMemo(
    () =>
      stock.historyItems.filter(item => historyFilter === 'all' || item.status === historyFilter),
    [stock.historyItems, historyFilter]
  );
  const isHistory = mode === 'discrepancies';
  const error = isHistory ? stock.historyError : stock.error;
  const loading = isHistory ? stock.historyLoading : stock.loading;
  return (
    <Workspace>
      <WorkspaceHeader
        eyebrow="Inventory ledger"
        title={isHistory ? 'Discrepancy History' : 'Stock Movements'}
        description="Trace physical receipts, consumption and stock reviews without changing historical movement records."
        actions={
          <>
            <Button onPress={stock.refreshData}>
              <RefreshCw aria-hidden="true" />
              Refresh
            </Button>
            <Button variant="primary" onPress={() => setAdjustOpen(true)}>
              <ClipboardList aria-hidden="true" />
              Adjust Inventory
            </Button>
          </>
        }
      />
      <div className={s.tabs} aria-label="Ledger view">
        <Button
          variant={!isHistory ? 'primary' : 'secondary'}
          aria-pressed={!isHistory}
          onPress={() => setMode('movements')}
        >
          Stock Movements
        </Button>
        <Button
          variant={isHistory ? 'primary' : 'secondary'}
          aria-pressed={isHistory}
          onPress={() => setMode('discrepancies')}
        >
          Discrepancy History
        </Button>
      </div>
      <div className={s.stats}>
        <Stat label="Records" value={isHistory ? history.length : movements.length} />
        <Stat
          label={isHistory ? 'Active' : 'Inbound'}
          value={
            isHistory
              ? history.filter(item => item.status === 'Active').length
              : movements.filter(item => item.quantity > 0).length
          }
          icon={<ArrowDownLeft />}
        />
        <Stat
          label={isHistory ? 'Resolved' : 'Outbound'}
          value={
            isHistory
              ? history.filter(item => item.status === 'Resolved').length
              : movements.filter(item => item.quantity < 0).length
          }
          icon={<ArrowUpRight />}
        />
        <Stat
          label={isHistory ? 'Acknowledged' : 'Physical units'}
          value={
            isHistory
              ? history.filter(item => item.status === 'Acknowledged').length
              : new Set(movements.map(item => item.unit)).size
          }
          detail="Quantities remain in their recorded units."
        />
      </div>
      <Panel title="Ledger filters">
        <div className={s.formGrid}>
          <Field
            label="Start Date"
            type="date"
            value={startDate}
            onChange={event => setStartDate(event.target.value)}
          />
          <Field
            label="End Date"
            type="date"
            value={endDate}
            onChange={event => setEndDate(event.target.value)}
          />
          <ComboBoxField
            label="Ingredient filter"
            value={ingredientId}
            onChange={setIngredientId}
            options={options}
          />
          {isHistory ? (
            <SelectField
              label="History status"
              value={historyFilter}
              onChange={setHistoryFilter}
              options={[
                { id: 'all', label: 'All Statuses' },
                ...Array.from(new Set(stock.historyItems.map(item => item.status)))
                  .sort()
                  .map(id => ({ id, label: id })),
              ]}
            />
          ) : (
            <SelectField
              label="Movement type"
              value={typeFilter}
              onChange={setTypeFilter}
              options={[
                { id: 'all', label: 'All Types' },
                ...Array.from(new Set(stock.movements.map(item => item.type))).map(id => ({
                  id,
                  label: id,
                })),
              ]}
            />
          )}
          <Button
            onPress={() => {
              setIngredientId(null);
              setTypeFilter('all');
              setHistoryFilter('all');
            }}
          >
            Clear item filters
          </Button>
        </div>
      </Panel>
      <Panel flush>
        {loading ? (
          <Notice live>Loading ledger…</Notice>
        ) : error ? (
          <Notice tone="error">
            {String(error)} <Button onPress={stock.refreshData}>Retry</Button>
          </Notice>
        ) : isHistory ? (
          <DataTable
            label="Discrepancy history"
            data={history}
            columns={historyColumns}
            emptyMessage="No discrepancies match these filters."
          />
        ) : (
          <DataTable
            label="Stock movements"
            data={movements}
            columns={movementColumns}
            emptyMessage="No movements match these filters."
          />
        )}
      </Panel>
      <ModalDialog
        open={adjustOpen}
        onClose={() => setAdjustOpen(false)}
        title="Adjust Inventory"
        actions={
          <>
            <Button onPress={() => setAdjustOpen(false)}>Cancel</Button>
            <Button
              variant="primary"
              isDisabled={!adjustIngredientId}
              onPress={() =>
                navigate('/inventory/table', {
                  state: { focusStock: { ingredientId: Number(adjustIngredientId) } },
                })
              }
            >
              Open Inventory Count
            </Button>
          </>
        }
      >
        <div className={s.stack}>
          <Notice>
            Count the selected ingredient against its actual inventory and lots. Its signed
            adjustment will appear in the ledger.
          </Notice>
          <ComboBoxField
            label="Select Ingredient"
            value={adjustIngredientId}
            onChange={setAdjustIngredientId}
            options={options}
          />
        </div>
      </ModalDialog>
    </Workspace>
  );
}
