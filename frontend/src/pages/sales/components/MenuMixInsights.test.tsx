import React from 'react';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import * as forecast from '../../../api/forecast';
import MenuMixInsightsBasic from './MenuMixInsightsBasic';
import MenuMixInsightsPro from './MenuMixInsightsPro';

jest.mock('../../../api/forecast', () => ({
  getSalesDateRange: jest.fn(),
  getSalesBreakdown: jest.fn(),
  getSalesOverTime: jest.fn(),
  getTopBottomItems: jest.fn(),
  getSalesBreakdownPro: jest.fn(),
  getSalesOverTimePro: jest.fn(),
  getTopBottomItemsPro: jest.fn(),
}));
jest.mock('../charts/SalesBreakdownChart', () => () => null);
jest.mock('../charts/SalesOverTimeChart', () => () => null);
jest.mock('recharts', () => ({
  ResponsiveContainer: () => null,
  BarChart: () => null,
  Bar: () => null,
  XAxis: () => null,
  YAxis: () => null,
  Tooltip: () => null,
}));

const rows = Array.from({ length: 15 }, (_, index) => ({
  menu_item_id: index + 1,
  menu_item_name: `Item ${index + 1}`,
  category: 'Lunch',
  sales_channel: 'Dine-in',
  quantity_sold: 15 - index,
  revenue: (15 - index) * 10,
  recipe_cost: 5,
  total_cost: (15 - index) * 5,
  contribution_margin: (15 - index) * 5,
  gross_margin_pct: 50,
  food_cost_pct: 50,
  metric: 15 - index,
  percent_of_total: ((15 - index) / 120) * 100,
}));

beforeEach(() => {
  jest.resetAllMocks();
  (forecast.getSalesDateRange as jest.Mock).mockResolvedValue({});
  for (const method of ['getSalesBreakdown', 'getSalesBreakdownPro'])
    (forecast[method] as jest.Mock).mockResolvedValue(rows);
  for (const method of ['getSalesOverTime', 'getSalesOverTimePro'])
    (forecast[method] as jest.Mock).mockResolvedValue([]);
  for (const method of ['getTopBottomItems', 'getTopBottomItemsPro'])
    (forecast[method] as jest.Mock).mockImplementation((_start, _end, _revenue, top, count) =>
      Promise.resolve(
        [...rows].sort((a, b) => (top ? b.metric - a.metric : a.metric - b.metric)).slice(0, count)
      )
    );
});

it.each([
  ['Basic', MenuMixInsightsBasic, 'getTopBottomItems'],
  ['Full', MenuMixInsightsPro, 'getTopBottomItemsPro'],
] as const)(
  '%s requests the actual bottom-ranked items and preserves item count',
  async (_tier, Component, method) => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <Component />
      </QueryClientProvider>
    );
    const count = await screen.findByLabelText('Item count');
    await userEvent.clear(count);
    await userEvent.type(count, '5');
    await userEvent.click(screen.getByRole('button', { name: 'Bottom' }));
    await waitFor(() =>
      expect(forecast[method]).toHaveBeenLastCalledWith(
        expect.any(String),
        expect.any(String),
        true,
        false,
        10
      )
    );
    await userEvent.click(await screen.findByText(/View bottom items values/));
    const table = screen.getByRole('table', { name: /^Bottom items values/ });
    expect(within(table).getByRole('cell', { name: 'Item 15' })).toBeInTheDocument();
    expect(within(table).queryByRole('cell', { name: 'Item 1' })).not.toBeInTheDocument();
    expect(screen.getByLabelText('Item count')).toHaveValue(5);
  }
);
