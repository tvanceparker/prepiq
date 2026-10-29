import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import EmployeeDialog from './UserManagementBasicModal';

it('requires an explicit role and submits the create contract with nullable optional fields', async () => {
  const user = userEvent.setup();
  const save = jest.fn().mockResolvedValue(undefined);
  render(
    <EmployeeDialog
      employee={null}
      roles={[
        { role_id: 31, name: 'Admin' },
        { role_id: 32, name: 'Kitchen' },
      ]}
      onSave={save}
      onClose={jest.fn()}
    />
  );
  await user.type(screen.getByRole('textbox', { name: 'Name' }), 'Taylor');
  await user.type(screen.getByRole('textbox', { name: 'Username' }), 'taylor');
  await user.type(screen.getByRole('textbox', { name: 'Email' }), 'taylor@example.com');
  await user.type(screen.getByLabelText('Password'), 'test-only-secret');
  await user.click(screen.getByRole('button', { name: 'Save employee' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Choose a role.');
  expect(save).not.toHaveBeenCalled();
  await user.click(screen.getByRole('button', { name: /Role$/ }));
  await user.click(screen.getByRole('option', { name: 'Kitchen' }));
  await user.click(screen.getByRole('button', { name: 'Save employee' }));
  await waitFor(() => expect(save).toHaveBeenCalledTimes(1));
  expect(save).toHaveBeenCalledWith({
    name: 'Taylor',
    username: 'taylor',
    email: 'taylor@example.com',
    phone: null,
    role_id: 32,
    pay_rate: null,
    employment_type: 'hourly',
    password: 'test-only-secret',
    is_active: true,
  });
});
