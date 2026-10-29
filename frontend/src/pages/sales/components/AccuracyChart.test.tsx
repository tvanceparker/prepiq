import React from 'react';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import AccuracyChart from './AccuracyChart';

// Chart layout is a browser concern; retain the accessible values for this regression.
jest.mock('recharts', () => ({
  ResponsiveContainer: () => <svg aria-label="Forecast accuracy plot" />,
  LineChart: () => null,
  Line: () => null,
  XAxis: () => null,
  YAxis: () => null,
  Tooltip: () => null,
  Legend: () => null,
  CartesianGrid: () => null,
}));

it('keeps unscored accuracy missing while preserving a measured perfect score', async () => {
  render(
    <AccuracyChart
      data={[
        { date: '2026-10-26', menu_item_name: 'House burger', error_percentage: null },
        { date: '2026-10-27', menu_item_name: 'House burger', error_percentage: 0 },
      ]}
    />
  );
  await userEvent.click(screen.getByText(/View daily forecast accuracy values/));
  const missing = await screen.findByRole('row', { name: '2026-10-26 —' });
  const measured = screen.getByRole('row', { name: '2026-10-27 100' });
  expect(within(missing).getByText('—')).toBeInTheDocument();
  expect(within(missing).queryByText('100')).not.toBeInTheDocument();
  expect(within(measured).getByText('100')).toBeInTheDocument();
});
