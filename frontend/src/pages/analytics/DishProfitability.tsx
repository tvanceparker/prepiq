import React from 'react';
import { useDishProfitability } from './hooks/useDishProfitability';
import { Workspace, WorkspaceHeader, Panel, Stat } from '../../ui/workspace';
import { Button, Field, SelectField, Notice } from '../../ui/controls';
import { DataTable, type ColumnDef } from '../../ui/DataTable';
import type { DishProfitabilityItem } from '../../interfaces/analytics';
import styles from '../sales/Reports.module.css';
const money = (value: number) => `$${Number(value || 0).toFixed(2)}`;
export default function DishProfitability() {
  const {
    startDate,
    endDate,
    setStartDate,
    setEndDate,
    search,
    setSearch,
    category,
    setCategory,
    sortKey,
    setSortKey,
    query,
    items,
    categories,
    summary,
    topBottom,
    setQuickRange,
  } = useDishProfitability();
  const columns: ColumnDef<DishProfitabilityItem>[] = [
    { accessorKey: 'name', header: 'Dish' },
    { accessorKey: 'category', header: 'Category' },
    { accessorKey: 'price', header: 'Price', cell: ({ getValue }) => money(Number(getValue())) },
    {
      accessorKey: 'total_food_cost',
      header: 'Food Cost',
      cell: ({ getValue }) => money(Number(getValue())),
    },
    {
      accessorKey: 'food_cost_pct',
      header: 'Food Cost %',
      cell: ({ getValue }) => `${Number(getValue()).toFixed(1)}%`,
    },
    {
      accessorKey: 'gross_margin',
      header: 'Margin',
      cell: ({ getValue }) => money(Number(getValue())),
    },
  ];
  return (
    <Workspace>
      <WorkspaceHeader
        eyebrow="Profit & waste analytics"
        title="Dish Profitability"
        description="Latest food cost per dish uses the most recent delivered ingredient prices and batch recipe costs."
      />
      <Panel title="Report filters">
        <div className={styles.row}>
          <Field
            label="Start date"
            type="date"
            value={startDate || ''}
            onChange={event => setStartDate(event.target.value)}
          />
          <Field
            label="End date"
            type="date"
            value={endDate || ''}
            onChange={event => setEndDate(event.target.value)}
          />
          {[30, 60, 90].map(days => (
            <Button size="small" key={days} onPress={() => setQuickRange(days)}>
              Last {days}d
            </Button>
          ))}
        </div>
        <div className={styles.row}>
          <Field
            label="Search dishes"
            type="search"
            value={search}
            onChange={event => setSearch(event.target.value)}
          />
          <SelectField
            label="Category"
            value={category || 'all'}
            onChange={key => setCategory(key === 'all' ? '' : key)}
            options={[
              { id: 'all', label: 'All categories' },
              ...categories.map(value => ({ id: value, label: value })),
            ]}
          />
          <SelectField
            label="Sort dishes"
            value={sortKey}
            onChange={value => setSortKey(value as typeof sortKey)}
            options={[
              { id: 'margin', label: 'Margin' },
              { id: 'foodCost', label: 'Food cost %' },
              { id: 'revenue', label: 'Revenue' },
            ]}
          />
        </div>
      </Panel>
      {query.isFetching && <Notice live>Calculating food costs…</Notice>}
      {query.error && (
        <Notice tone="error">
          Unable to load dish profitability. <Button onPress={() => query.refetch()}>Retry</Button>
        </Notice>
      )}
      {query.data && (
        <>
          <div className={styles.grid}>
            <Stat
              label="Average margin"
              value={money(summary.avgMargin)}
              detail="Price minus food cost, across listed dishes"
            />
            <Stat label="Average food cost %" value={`${summary.avgFoodCostPct.toFixed(1)}%`} />
            <Stat label="Dishes" value={items.length} />
          </div>
          <Panel title="Margin table">
            <DataTable
              label="Dish margins"
              data={items}
              columns={columns}
              getRowId={row => String(row.menu_item_id)}
              emptyMessage="No dishes found for the selected filters."
            />
          </Panel>
          <div className={styles.grid}>
            {[
              ['Top performers', topBottom.top],
              ['Watchlist (lowest margin)', topBottom.bottom],
            ].map(([title, rows]) => (
              <Panel key={String(title)} title={String(title)}>
                {!(rows as DishProfitabilityItem[]).length ? (
                  <p>No dishes available.</p>
                ) : (
                  <ul>
                    {(rows as DishProfitabilityItem[]).map(item => (
                      <li key={item.menu_item_id}>
                        {item.name} · {item.category || 'Uncategorized'} ·{' '}
                        {money(item.gross_margin)} margin · {item.food_cost_pct.toFixed(1)}% food
                        cost
                      </li>
                    ))}
                  </ul>
                )}
              </Panel>
            ))}
          </div>
        </>
      )}
    </Workspace>
  );
}
