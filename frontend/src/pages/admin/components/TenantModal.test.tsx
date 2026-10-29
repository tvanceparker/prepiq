import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import TenantModal from './TenantModal';

it('keeps missing service days closed when saving a partial schedule and optional contacts', async () => {
  const user = userEvent.setup();
  const save = jest.fn().mockResolvedValue(undefined);
  render(
    <TenantModal
      visible
      onSave={save}
      onClose={jest.fn()}
      initialData={{
        name: 'Monday kitchen',
        email: 'operator@example.test',
        phone: '',
        address: '',
        city: '',
        state: '',
        zip_code: '',
        hours_of_operation: [
          { day: 'Monday', open_time: '10:00', close_time: '22:00', is_closed: false },
        ],
      }}
    />
  );
  await user.click(screen.getByRole('button', { name: 'Save restaurant' }));
  await waitFor(() => expect(save).toHaveBeenCalledTimes(1));
  const hours = save.mock.calls[0][0].hours_of_operation;
  expect(hours.filter(day => !day.is_closed)).toEqual([
    { day: 'Monday', open_time: '10:00', close_time: '22:00', is_closed: false },
  ]);
  expect(hours.filter(day => day.is_closed)).toHaveLength(6);
});
