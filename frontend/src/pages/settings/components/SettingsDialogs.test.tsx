import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import RestaurantDialog from './BasicRestaurantSettingsModal';
import AccountDialog from './BasicAccountSettingsModal';
import type { RestaurantSettings } from '../../../interfaces/settings';

const settings: RestaurantSettings = {
  forecast_length: 7,
  timezone: 'America/Boise',
  eod_run_when_closed: false,
  eod_run_after_close_mins: 60,
  sales_channels: ['Dine in'],
  inventory_deduction_mode: 'eod',
  settings: { sales_history_coverage: { start_date: '2026-01-01', end_date: '2026-10-28' } },
};
it('retains restaurant edits after a rejected save and submits only writable settings', async () => {
  const user = userEvent.setup();
  const save = jest.fn().mockRejectedValueOnce(new Error('Try again')).mockResolvedValue(settings);
  const close = jest.fn();
  render(<RestaurantDialog initial={settings} full onSave={save} onClose={close} />);
  const timezone = screen.getByRole('textbox', { name: 'Timezone' });
  await user.clear(timezone);
  await user.type(timezone, 'America/Denver');
  await user.click(screen.getByRole('button', { name: 'Save settings' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Try again');
  expect(timezone).toHaveValue('America/Denver');
  expect(close).not.toHaveBeenCalled();
  expect(save.mock.calls[0][0]).toEqual({
    forecast_length: 7,
    timezone: 'America/Denver',
    eod_run_when_closed: false,
    eod_run_after_close_mins: 60,
    sales_channels: ['Dine in'],
    inventory_deduction_mode: 'eod',
  });
  await user.click(screen.getByRole('button', { name: 'Save settings' }));
  await waitFor(() => expect(close).toHaveBeenCalledTimes(1));
});
it('keeps Basic settings within its writable feature set', async () => {
  const save = jest.fn().mockResolvedValue(settings);
  render(<RestaurantDialog initial={settings} full={false} onSave={save} onClose={jest.fn()} />);
  expect(screen.queryByText('Inventory deduction')).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Save settings' }));
  await waitFor(() => expect(save).toHaveBeenCalled());
  expect(save.mock.calls[0][0]).not.toHaveProperty('inventory_deduction_mode');
});
it('saves an explicit system appearance and preserves never-logout preference', async () => {
  const savePreferences = jest.fn().mockResolvedValue({ theme: 'system', auto_logout_minutes: 0 });
  const saved = jest.fn();
  render(
    <AccountDialog
      type="preferences"
      account={{
        name: 'Operator',
        email: 'operator@example.test',
        preferences: { theme: 'system', auto_logout_minutes: 0 },
      }}
      actions={{ savePreferences, updateLoading: false } as any}
      onClose={jest.fn()}
      onSaved={saved}
    />
  );
  expect(screen.getByRole('button', { name: /System Appearance/ })).toBeInTheDocument();
  expect(screen.getByRole('checkbox')).toBeChecked();
  await userEvent.click(screen.getByRole('button', { name: 'Save changes' }));
  await waitFor(() => expect(saved).toHaveBeenCalled());
  expect(savePreferences).toHaveBeenCalledWith({ theme: 'system', auto_logout_minutes: 0 });
});
it('shows account save failures inside the active dialog and retains the draft', async () => {
  const updateUserEmail = jest.fn().mockRejectedValue(new Error('Current password is incorrect'));
  const saved = jest.fn();
  render(
    <AccountDialog
      type="email"
      account={{ name: 'Operator', email: 'old@example.test' }}
      actions={{ updateUserEmail, updateLoading: false } as any}
      onClose={jest.fn()}
      onSaved={saved}
    />
  );
  fireEvent.change(screen.getByLabelText('Current password'), { target: { value: 'test-only' } });
  fireEvent.change(screen.getByLabelText('New email'), { target: { value: 'new@example.test' } });
  await userEvent.click(screen.getByRole('button', { name: 'Save changes' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Current password is incorrect');
  expect(screen.getByLabelText('New email')).toHaveValue('new@example.test');
  expect(saved).not.toHaveBeenCalled();
});
