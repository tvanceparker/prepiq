import { useId, useState } from 'react';
import {
  useReactTable,
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  getFilteredRowModel,
  getPaginationRowModel,
  getGroupedRowModel,
  getExpandedRowModel,
  type ColumnDef,
  type SortingState,
  type GroupingState,
  type ExpandedState,
  type ColumnFiltersState,
} from '@tanstack/react-table';
import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  ChevronLeft,
  ChevronRight,
  Minus,
  Plus,
} from 'lucide-react';
import { Button, Checkbox, Field, SelectField } from './controls';
import styles from './DataTable.module.css';

export type { ColumnDef } from '@tanstack/react-table';
interface DataTableProps<T> {
  label: string;
  data: T[];
  columns: ColumnDef<T, any>[];
  getRowId?: (row: T) => string;
  groupOptions?: Array<{ id: string; label: string }>;
  emptyMessage?: string;
  search?: boolean;
  filterable?: boolean;
  initialGrouping?: GroupingState;
  initialSorting?: SortingState;
}

/** Owns presentation state only; callers retain requests, mutations and domain calculations. */
export function DataTable<T>({
  label,
  data,
  columns,
  getRowId,
  groupOptions,
  emptyMessage = 'No matching records.',
  search = true,
  filterable = true,
  initialGrouping = [],
  initialSorting = [],
}: DataTableProps<T>) {
  const [sorting, setSorting] = useState<SortingState>(initialSorting);
  const [globalFilter, setGlobalFilter] = useState('');
  const [columnFilters, setColumnFilters] = useState<ColumnFiltersState>([]);
  const [grouping, setGrouping] = useState<GroupingState>(initialGrouping);
  const [expanded, setExpanded] = useState<ExpandedState>(true);
  const [showFilters, setShowFilters] = useState(false);
  const id = useId();
  const table = useReactTable({
    data,
    columns,
    getRowId,
    state: { sorting, globalFilter, columnFilters, grouping, expanded },
    onSortingChange: setSorting,
    onGlobalFilterChange: setGlobalFilter,
    onColumnFiltersChange: setColumnFilters,
    onGroupingChange: setGrouping,
    onExpandedChange: setExpanded,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
    getGroupedRowModel: getGroupedRowModel(),
    getExpandedRowModel: getExpandedRowModel(),
    columnResizeMode: 'onChange',
    defaultColumn: { minSize: 90, maxSize: 1200, size: 180, filterFn: 'includesString' },
    initialState: { pagination: { pageSize: 20 } },
  });
  const filteredCount = table.getFilteredRowModel().rows.length;
  return (
    <div className={styles.root}>
      {(search || filterable || groupOptions) && (
        <div className={styles.toolbar}>
          {search && (
            <div className={styles.search}>
              <Field
                label={`Search ${label.toLowerCase()}`}
                type="search"
                value={globalFilter}
                onChange={event => setGlobalFilter(event.target.value)}
                placeholder="Search records…"
              />
            </div>
          )}
          <div className={styles.tools}>
            {groupOptions && (
              <SelectField
                label="Group rows"
                value={grouping[0] || 'none'}
                onChange={value => setGrouping(value === 'none' ? [] : [value])}
                options={[{ id: 'none', label: 'No grouping' }, ...groupOptions]}
              />
            )}
            {filterable && (
              <Checkbox
                selected={showFilters}
                onChange={next => {
                  setShowFilters(next);
                  if (!next) setColumnFilters([]);
                }}
              >
                Column filters
              </Checkbox>
            )}
          </div>
        </div>
      )}
      <div
        className={styles.scroll}
        role="region"
        aria-label={`${label} table scroll area`}
        tabIndex={0}
      >
        <table className={styles.table} style={{ width: table.getTotalSize() }}>
          <caption>
            {label} · {filteredCount} {filteredCount === 1 ? 'record' : 'records'}
          </caption>
          <thead>
            {table.getHeaderGroups().map(group => (
              <tr key={group.id}>
                {group.headers.map(header => {
                  const title =
                    typeof header.column.columnDef.header === 'string'
                      ? header.column.columnDef.header
                      : header.column.id;
                  const direction = header.column.getIsSorted();
                  return (
                    <th
                      key={header.id}
                      scope="col"
                      style={{ width: header.getSize() }}
                      aria-sort={
                        direction ? (direction === 'asc' ? 'ascending' : 'descending') : undefined
                      }
                    >
                      {header.isPlaceholder ? null : header.column.getCanSort() ? (
                        <button
                          type="button"
                          className={styles.sort}
                          onClick={header.column.getToggleSortingHandler()}
                          aria-label={`Sort by ${title}`}
                        >
                          {flexRender(header.column.columnDef.header, header.getContext())}
                          {direction === 'asc' ? (
                            <ArrowUp aria-hidden="true" />
                          ) : direction === 'desc' ? (
                            <ArrowDown aria-hidden="true" />
                          ) : (
                            <ArrowUpDown aria-hidden="true" />
                          )}
                        </button>
                      ) : (
                        flexRender(header.column.columnDef.header, header.getContext())
                      )}
                      {header.column.getCanResize() && (
                        <span
                          role="separator"
                          aria-label={`Resize ${title}`}
                          aria-orientation="vertical"
                          aria-valuemin={header.column.columnDef.minSize ?? 90}
                          aria-valuemax={header.column.columnDef.maxSize ?? 1200}
                          aria-valuenow={header.getSize()}
                          tabIndex={0}
                          className={styles.resize}
                          onMouseDown={header.getResizeHandler()}
                          onTouchStart={header.getResizeHandler()}
                          onKeyDown={event => {
                            if (!['ArrowLeft', 'ArrowRight'].includes(event.key)) return;
                            event.preventDefault();
                            const size = Math.min(
                              header.column.columnDef.maxSize ?? 1200,
                              Math.max(
                                header.column.columnDef.minSize ?? 90,
                                header.getSize() + (event.key === 'ArrowRight' ? 16 : -16)
                              )
                            );
                            table.setColumnSizing(previous => ({
                              ...previous,
                              [header.column.id]: size,
                            }));
                          }}
                        />
                      )}
                      {showFilters && header.column.getCanFilter() && (
                        <div className={styles.filter}>
                          <Field
                            label={`Filter ${title}`}
                            value={String(header.column.getFilterValue() ?? '')}
                            onChange={event => header.column.setFilterValue(event.target.value)}
                          />
                        </div>
                      )}
                    </th>
                  );
                })}
              </tr>
            ))}
          </thead>
          <tbody>
            {table.getRowModel().rows.map(row => (
              <tr key={row.id}>
                {row.getVisibleCells().map(cell => (
                  <td key={cell.id}>
                    {cell.getIsGrouped() ? (
                      <Button
                        variant="ghost"
                        size="small"
                        onPress={row.getToggleExpandedHandler()}
                        aria-expanded={row.getIsExpanded()}
                      >
                        {row.getIsExpanded() ? (
                          <Minus aria-hidden="true" />
                        ) : (
                          <Plus aria-hidden="true" />
                        )}
                        {String(cell.getValue() ?? 'Uncategorized')} ({row.subRows.length})
                      </Button>
                    ) : cell.getIsAggregated() ? (
                      flexRender(
                        cell.column.columnDef.aggregatedCell ?? cell.column.columnDef.cell,
                        cell.getContext()
                      )
                    ) : cell.getIsPlaceholder() ? null : (
                      flexRender(cell.column.columnDef.cell, cell.getContext())
                    )}
                  </td>
                ))}
              </tr>
            ))}
            {!table.getRowModel().rows.length && (
              <tr>
                <td colSpan={columns.length} className={styles.empty}>
                  {emptyMessage}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      <div className={styles.footer}>
        <span aria-live="polite">
          Page {table.getState().pagination.pageIndex + 1} of {Math.max(table.getPageCount(), 1)}
        </span>
        <nav className={styles.pagination} aria-label={`${label} pagination`}>
          <label htmlFor={id}>Rows per page</label>
          <select
            id={id}
            className={styles.pageSize}
            value={table.getState().pagination.pageSize}
            onChange={event => table.setPageSize(Number(event.target.value))}
          >
            {[10, 20, 50, 100].map(size => (
              <option key={size}>{size}</option>
            ))}
          </select>
          <Button
            size="small"
            onPress={() => table.previousPage()}
            isDisabled={!table.getCanPreviousPage()}
            aria-label="Previous page"
          >
            <ChevronLeft aria-hidden="true" />
          </Button>
          <Button
            size="small"
            onPress={() => table.nextPage()}
            isDisabled={!table.getCanNextPage()}
            aria-label="Next page"
          >
            <ChevronRight aria-hidden="true" />
          </Button>
        </nav>
      </div>
    </div>
  );
}
