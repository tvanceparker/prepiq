import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import '@testing-library/jest-dom';
import AlertsFeedBasic from './AlertsFeedBasic';
import useAlertsFeed from '../hooks/useAlertsFeed';

jest.mock('../hooks/useAlertsFeed', () => ({ __esModule: true, default: jest.fn() }));
jest.mock('../../../contexts/AuthContext', () => ({
  AuthContext: require('react').createContext({ permissions: [], tier: 'full' }),
}));
jest.mock('../hooks/useMediaQuery', () => () => false);
jest.mock('../../../api/eod', () => ({ fetchLatestEodSummary: () => Promise.resolve(null) }));
jest.mock('react-router-dom', () => ({
  ...jest.requireActual('react-router-dom'),
  useNavigate: () => jest.fn(),
}));
jest.mock('./AlertsFeedTableBasic', () => ({ alerts, onResolve }: any) => (
  <button onClick={() => onResolve(alerts[0].alert_id)}>Resolve row</button>
));

it('shows failure feedback when resolution fails and never announces success', async () => {
  const resolve = jest.fn().mockRejectedValue(new Error('Rejected'));
  (useAlertsFeed as jest.Mock).mockReturnValue({
    alerts: [
      {
        alert_id: 1,
        alert_type: 'Inventory:DeductionFailed',
        status: 'active',
        severity: 'urgent',
        is_acknowledged: false,
        message: 'Stock is short',
      },
    ],
    loading: false,
    error: null,
    hasMore: false,
    loadMore: jest.fn(),
    acknowledge: jest.fn(),
    resolve,
    fix: jest.fn(),
    isFixable: () => true,
    setFeedMode: jest.fn(),
  });
  render(<AlertsFeedBasic />);
  fireEvent.click(screen.getByRole('button', { name: 'Resolve row' }));
  expect(await screen.findByText('Failed to resolve alert')).toBeInTheDocument();
  expect(screen.queryByText('Alert resolved')).not.toBeInTheDocument();
  expect(resolve).toHaveBeenCalledWith(1);
});
