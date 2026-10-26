import { useCallback, useEffect, useMemo, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { Boxes, Layers3, PackageCheck, RefreshCw } from 'lucide-react';
import { DataTable, type ColumnDef } from '../../ui/DataTable';
import { Badge, Button, Notice } from '../../ui/controls';
import {
  Workspace,
  WorkspaceHeader,
  Panel,
  Stat,
  EmptyState,
  workspaceStyles as s,
} from '../../ui/workspace';
import { useUIStore } from '../../stores/uiStore';
import { useInventoryTable } from './hooks/useInventoryTable';
import PackagingPopper from './components/PackagingPopper';
import ChipInfoPopper from './components/ChipInfoPopper';
import LotAdjustDialog from './components/LotAdjustDialog';
import type { InventoryItem, IngredientStockLevel } from '../../interfaces/inventory';

export const formatInventoryNumber = (value: number) =>
  Number.isFinite(value) ? value.toLocaleString('en-US') : '0';

export const getPackSummary = (item: InventoryItem) => {
  const packLots = (item.packaging_breakdown || []).filter(
    lot =>
      typeof lot.approx_packages_remaining === 'number' &&
      Number.isFinite(lot.approx_packages_remaining)
  );

  if (packLots.length === 0) {
    return null;
  }

  const totalApproxPackages = packLots.reduce(
    (sum, lot) => sum + Number(lot.approx_packages_remaining || 0),
    0
  );

  if (totalApproxPackages <= 0) {
    return null;
  }

  const packProfiles = new Set(
    packLots.map(
      lot =>
        `${lot.pack_size ?? 'na'}:${lot.quantity_per_pack_item ?? 'na'}:${lot.supplier_unit || lot.unit || item.unit}`
    )
  );

  if (packProfiles.size === 1) {
    const sampleLot = packLots[0];
    const packUnit = sampleLot.supplier_unit || sampleLot.unit || item.unit;
    const descriptor =
      sampleLot.pack_size && sampleLot.quantity_per_pack_item
        ? ` (${formatInventoryNumber(sampleLot.pack_size)} x ${formatInventoryNumber(sampleLot.quantity_per_pack_item)} ${packUnit})`
        : sampleLot.quantity_per_pack_item
          ? ` (${formatInventoryNumber(sampleLot.quantity_per_pack_item)} ${packUnit} each)`
          : '';

    return `~${formatInventoryNumber(totalApproxPackages)} ${
      totalApproxPackages === 1 ? 'pack' : 'packs'
    }${descriptor}`;
  }

  return `~${formatInventoryNumber(totalApproxPackages)} packs across mixed pack sizes`;
};

export const formatWatchChipLabel = (item: IngredientStockLevel) => {
  const stockText = `${formatInventoryNumber(item.current_stock)} ${item.unit}`;

  if (!item.watch_threshold) {
    return `${item.ingredient_name} · ${stockText} · threshold unavailable`;
  }

  return `${item.ingredient_name} · ${stockText} / ${formatInventoryNumber(item.watch_threshold)} ${
    item.unit
  } · ${item.watch_threshold_label || 'Watch threshold'}`;
};

export const buildReorderBuckets = (stockLevels: IngredientStockLevel[]) => {
  const belowOrAt: IngredientStockLevel[] = [];
  const nearing: IngredientStockLevel[] = [];

  stockLevels.forEach(level => {
    if (level.status === 'critical' || level.status === 'low') {
      belowOrAt.push(level);
    } else if (level.status === 'warning') {
      nearing.push(level);
    }
  });

  return {
    belowOrAt,
    nearing,
  };
};

export default function InventoryTable() {
  const stock = useInventoryTable();
  const {
    inventory,
    loading,
    error,
    stockLevels,
    stockLoading,
    stockError,
    discrepancies,
    adjustInventory,
    setCurrentStock,
    adjusting,
  } = stock;
  const showToast = useUIStore(state => state.showSnackbar);
  const [filter, setFilter] = useState('all');
  const [activeRow, setActiveRow] = useState<InventoryItem | null>(null);
  const [lotOpen, setLotOpen] = useState(false);
  const [adjustOpen, setAdjustOpen] = useState(false);
  const [adjustMode, setAdjustMode] = useState<'review' | 'lot-adjust'>('review');
  const [adjustLotId, setAdjustLotId] = useState<number | null>(null);
  const [logTarget, setLogTarget] = useState<{
    lotId: number;
    type: 'added' | 'used' | 'wasted';
  } | null>(null);
  const location = useLocation();
  const navigate = useNavigate();
  const rowKey = (row: Pick<InventoryItem, 'ingredient_id' | 'batch_recipe_id'>) =>
    row.ingredient_id != null ? `ingredient:${row.ingredient_id}` : `batch:${row.batch_recipe_id}`;
  const discrepanciesByItem = useMemo(
    () => new Map(discrepancies.map(item => [rowKey(item), item])),
    [discrepancies]
  );
  const openCount = useCallback((row: InventoryItem) => {
    setActiveRow(row);
    setAdjustMode('review');
    const preferred = [...(row.packaging_breakdown || [])]
      .filter(lot => lot.remaining_quantity > 0)
      .sort((a, b) => a.delivery_date.localeCompare(b.delivery_date) || a.lot_id - b.lot_id)[0];
    setAdjustLotId(preferred?.lot_id ?? null);
    setAdjustOpen(true);
  }, []);
  useEffect(() => {
    const state = location.state as {
      focusReview?: { ingredientId?: number; batchRecipeId?: number };
      focusStock?: { ingredientId?: number; batchRecipeId?: number };
    } | null;
    const target = state?.focusReview || state?.focusStock;
    if (!target || loading || error) return;
    setFilter(state?.focusReview ? 'review' : 'all');
    const found = inventory.find(
      row =>
        (target.ingredientId != null && row.ingredient_id === target.ingredientId) ||
        (target.batchRecipeId != null && row.batch_recipe_id === target.batchRecipeId)
    );
    if (found) openCount(found);
    else
      showToast(
        'No inventory record was found for this item. Receive stock before recording a count.',
        'warning'
      );
    navigate(location.pathname, { replace: true, state: null });
  }, [
    location.state,
    location.pathname,
    inventory,
    loading,
    error,
    navigate,
    openCount,
    showToast,
  ]);
  const filtered = inventory.filter(row =>
    filter === 'ingredients'
      ? row.batch_recipe_id == null
      : filter === 'batches'
        ? row.batch_recipe_id != null
        : filter === 'review'
          ? discrepanciesByItem.has(rowKey(row))
          : true
  );
  const buckets = buildReorderBuckets(stockLevels);
  const unavailable = stockLevels.filter(item => item.status === 'unavailable').length;
  const columns: ColumnDef<InventoryItem>[] = [
    {
      accessorKey: 'ingredient_name',
      header: 'Item',
      size: 260,
      cell: ({ row }) => (
        <div>
          <strong>{row.original.ingredient_name}</strong>
          {row.original.batch_recipe_id != null && <p className={s.muted}>Prepared batch</p>}
        </div>
      ),
    },
    {
      accessorKey: 'category',
      header: 'Category',
      size: 150,
      cell: ({ getValue }) => String(getValue() || 'Uncategorized'),
    },
    {
      accessorKey: 'quantity_on_hand',
      header: 'On hand',
      size: 250,
      aggregationFn: 'sum',
      aggregatedCell: () => <span className={s.muted}>See individual units</span>,
      cell: ({ row }) => (
        <div>
          <strong>
            {formatInventoryNumber(row.original.quantity_on_hand)} {row.original.unit}
          </strong>
          {getPackSummary(row.original) && (
            <p className={s.muted}>{getPackSummary(row.original)}</p>
          )}
        </div>
      ),
    },
    {
      id: 'review',
      header: 'Review',
      size: 140,
      enableSorting: false,
      enableColumnFilter: false,
      cell: ({ row }) =>
        stock.discrepancyError ? (
          <Badge tone="error">Review unavailable</Badge>
        ) : stock.discrepancyLoading ? (
          <Badge>Checking review</Badge>
        ) : discrepanciesByItem.has(rowKey(row.original)) ? (
          <Badge tone="warning">Needs review</Badge>
        ) : (
          <Badge>Up to date</Badge>
        ),
    },
    {
      id: 'actions',
      header: 'Actions',
      size: 280,
      enableSorting: false,
      enableColumnFilter: false,
      cell: ({ row }) => (
        <div className={s.actions}>
          <Button
            size="small"
            onPress={() => {
              setActiveRow(row.original);
              setLotOpen(true);
            }}
          >
            View lots
          </Button>
          <Button size="small" onPress={() => openCount(row.original)}>
            Set current stock
          </Button>
        </div>
      ),
    },
  ];
  return (
    <Workspace>
      <WorkspaceHeader
        eyebrow="Inventory / Stock control"
        title="Inventory"
        description="Physical stock, lot history and count corrections in one workspace."
        actions={
          <Button
            onPress={() => {
              void stock.refreshInventory();
              void stock.refreshStockLevels();
              void stock.refreshDiscrepancies();
            }}
          >
            <RefreshCw aria-hidden="true" />
            Refresh
          </Button>
        }
      />
      <div className={s.stats}>
        <Stat
          label="Stocked items"
          value={loading || error ? '—' : inventory.length}
          detail="Ingredients and prepared batches"
          icon={<Boxes aria-hidden="true" />}
        />
        <Stat
          label="Categories"
          value={
            loading || error
              ? '—'
              : new Set(inventory.map(item => item.category).filter(Boolean)).size
          }
          detail="Across the inventory"
          icon={<Layers3 aria-hidden="true" />}
        />
        <Stat
          label="Lots on record"
          value={
            loading || error
              ? '—'
              : inventory.reduce((sum, item) => sum + (item.packaging_breakdown?.length || 0), 0)
          }
          icon={<PackageCheck aria-hidden="true" />}
        />
        <Stat
          label="Items needing review"
          value={
            stock.discrepancyLoading || stock.discrepancyError ? '—' : discrepanciesByItem.size
          }
          detail="Linked deduction discrepancies"
        />
      </div>
      <details className={s.details}>
        <summary>
          Stock watch{' '}
          <Badge tone={buckets.belowOrAt.length ? 'warning' : undefined}>
            {buckets.belowOrAt.length} at or below threshold
          </Badge>{' '}
          <Badge>{buckets.nearing.length} nearing threshold</Badge>
          {unavailable > 0 && <Badge tone="warning">{unavailable} unavailable</Badge>}
          {stockError && <Badge tone="error">Unavailable</Badge>}
        </summary>
        <p className={s.muted}>
          Uses the safety buffer when one is computed and falls back to reorder point.
        </p>
        <div className={s.stack}>
          {stockLoading && <p role="status">Loading stock thresholds…</p>}
          {stockError && (
            <Notice tone="error">
              Stock thresholds could not be loaded.{' '}
              <Button
                size="small"
                onPress={() => {
                  void stock.refreshStockLevels();
                }}
              >
                Retry thresholds
              </Button>
            </Notice>
          )}
          {unavailable > 0 && (
            <Notice tone="warning">
              {unavailable} {unavailable === 1 ? 'item still need' : 'items still need'} a finalized
              forecast or replenishment policy before a stock threshold is available.
            </Notice>
          )}
          <div className={s.grid}>
            <div className={s.stack}>
              <h3>At or below watch threshold</h3>
              {buckets.belowOrAt.length ? (
                buckets.belowOrAt.map(item => (
                  <Badge key={item.ingredient_id} tone="warning">
                    {formatWatchChipLabel(item)}
                  </Badge>
                ))
              ) : (
                <p className={s.muted}>No items below the current threshold.</p>
              )}
            </div>
            <div className={s.stack}>
              <h3>Nearing watch threshold</h3>
              {buckets.nearing.length ? (
                buckets.nearing.map(item => (
                  <Badge key={item.ingredient_id}>{formatWatchChipLabel(item)}</Badge>
                ))
              ) : (
                <p className={s.muted}>No items nearing the current threshold.</p>
              )}
            </div>
          </div>
        </div>
      </details>
      {stock.discrepancyError && (
        <Notice tone="error">
          Review state could not be loaded.{' '}
          <Button
            size="small"
            onPress={() => {
              void stock.refreshDiscrepancies();
            }}
          >
            Retry reviews
          </Button>
        </Notice>
      )}
      <Panel title="Stock ledger" actions={<Badge>{filtered.length} items</Badge>} flush>
        <div className={s.panelBody}>
          <div className={s.actions} role="group" aria-label="Inventory type">
            {[
              ['all', 'All items'],
              ['ingredients', 'Ingredients'],
              ['batches', 'Batch recipes'],
              ['review', 'Needs review'],
            ].map(([value, label]) => (
              <Button
                key={value}
                size="small"
                variant={filter === value ? 'primary' : 'secondary'}
                aria-pressed={filter === value}
                onPress={() => setFilter(value)}
              >
                {label}
              </Button>
            ))}
          </div>
        </div>
        {loading ? (
          <div className={s.empty} role="status">
            Loading inventory…
          </div>
        ) : error ? (
          <div className={s.panelBody}>
            <Notice tone="error">
              Inventory could not be loaded.{' '}
              <Button
                onPress={() => {
                  void stock.refreshInventory();
                }}
              >
                Retry inventory
              </Button>
            </Notice>
          </div>
        ) : !inventory.length ? (
          <EmptyState title="No stock on record">
            Receive a purchase order or complete a prep batch to create inventory.
          </EmptyState>
        ) : (
          <DataTable
            label="Inventory"
            data={filtered}
            columns={columns}
            getRowId={row => String(row.inventory_id)}
            groupOptions={[{ id: 'category', label: 'Category' }]}
          />
        )}
      </Panel>
      <PackagingPopper
        open={lotOpen}
        lots={activeRow?.packaging_breakdown || []}
        batchRecipeId={activeRow?.batch_recipe_id ?? null}
        onClose={() => setLotOpen(false)}
        onChipClick={(lotId, type) => setLogTarget({ lotId, type })}
        onAdjustLot={lotId => {
          setAdjustLotId(lotId);
          setAdjustMode('lot-adjust');
          setLotOpen(false);
          setAdjustOpen(true);
        }}
      />
      <ChipInfoPopper
        lotId={logTarget?.lotId ?? null}
        type={logTarget?.type ?? null}
        open={Boolean(logTarget)}
        onClose={() => setLogTarget(null)}
      />
      {activeRow && (
        <LotAdjustDialog
          open={adjustOpen}
          onClose={() => setAdjustOpen(false)}
          mode={adjustMode}
          inventoryId={activeRow.inventory_id}
          inventoryName={activeRow.ingredient_name}
          unit={activeRow.unit}
          inventoryQuantity={activeRow.quantity_on_hand}
          lots={activeRow.packaging_breakdown || []}
          defaultLotId={adjustLotId}
          reviewDiscrepancy={discrepanciesByItem.get(rowKey(activeRow))}
          loading={adjusting}
          onSubmitAdjustment={async payload => {
            const response = await adjustInventory(payload);
            showToast(response.message || 'Inventory adjusted.', 'success');
          }}
          onSubmitCount={async payload => {
            const response = await setCurrentStock(payload);
            showToast(
              `Quantity on hand set to ${response.current_quantity_on_hand} ${activeRow.unit}. ${response.resolved_deduction_alerts || 0} review alerts cleared.`,
              'success'
            );
          }}
        />
      )}
    </Workspace>
  );
}
