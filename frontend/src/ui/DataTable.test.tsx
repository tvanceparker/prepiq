import { fireEvent, render, screen, within } from '@testing-library/react';
import { DataTable } from './DataTable';

const data = Array.from({ length: 25 }, (_, index) => ({
  id: index,
  name: `Item ${String(index).padStart(2, '0')}`,
  category: index < 12 ? 'Produce' : 'Dry goods',
  quantity: index,
}));
const columns = [
  { accessorKey: 'name', header: 'Name' },
  { accessorKey: 'category', header: 'Category' },
  { accessorKey: 'quantity', header: 'Quantity', aggregationFn: 'sum' as const },
];

test('search and sorting operate on records rather than their displayed page', () => {
  render(<DataTable label="Stock" data={data} columns={columns} />);
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'Item 24' } });
  expect(screen.getByText('Item 24')).toBeInTheDocument();
  expect(screen.queryByText('Item 00')).not.toBeInTheDocument();
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: '' } });
  fireEvent.click(screen.getByRole('button', { name: 'Sort by Name' }));
  fireEvent.click(screen.getByRole('button', { name: 'Sort by Name' }));
  const rows = within(screen.getByRole('table')).getAllByRole('row');
  expect(rows[1]).toHaveTextContent('Item 24');
  expect(screen.getByRole('columnheader', { name: /^Name/ })).toHaveAttribute(
    'aria-sort',
    'descending'
  );
});

test('pagination, column filters and keyboard resizing retain accessible controls', async () => {
  render(<DataTable label="Stock" data={data} columns={columns} />);
  expect(screen.queryByText('Item 24')).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Next page' }));
  expect(screen.getByText('Item 24')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('checkbox', { name: 'Column filters' }));
  fireEvent.change(screen.getByLabelText('Filter Name'), { target: { value: 'Item 03' } });
  expect(await screen.findByText('Item 03')).toBeInTheDocument();
  const resize = screen.getByRole('separator', { name: 'Resize Name' });
  const before = Number(resize.getAttribute('aria-valuenow'));
  fireEvent.keyDown(resize, { key: 'ArrowRight' });
  expect(resize).toHaveAttribute('aria-valuenow', String(before + 16));
  fireEvent.change(screen.getByLabelText('Filter Name'), { target: { value: '' } });
  fireEvent.change(screen.getByLabelText('Filter Quantity'), { target: { value: '24' } });
  expect(await screen.findByText('Item 24')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('checkbox', { name: 'Column filters' }));
  expect(screen.getByText('Item 00')).toBeInTheDocument();
});

test('grouping preserves expandable groups and aggregate values', () => {
  render(
    <DataTable
      label="Stock"
      data={data}
      columns={columns}
      groupOptions={[{ id: 'category', label: 'Category' }]}
    />
  );
  fireEvent.click(screen.getByRole('button', { name: /Group rows/ }));
  fireEvent.click(screen.getByRole('option', { name: 'Category' }));
  const group = screen.getByRole('button', { name: 'Produce (12)' });
  expect(group).toHaveAttribute('aria-expanded', 'true');
  fireEvent.click(group);
  expect(group).toHaveAttribute('aria-expanded', 'false');
  expect(screen.queryByText('Item 00')).not.toBeInTheDocument();
});
