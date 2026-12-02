import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { AuthContext } from '../../contexts/AuthContext';
import { enterDemo } from '../../api/auth';
import DemoEntry from './DemoEntry';

jest.mock('../../api/auth', () => ({ enterDemo: jest.fn() }));
const enter = enterDemo as jest.Mock;
const response = {
  access_token: 'demo-token',
  subscription_tier: 'full',
  restaurant_id: 9,
  employee_id: 508,
  name: 'Demo',
  preferences: {},
  demo_visitor: true,
};
beforeEach(() => {
  jest.clearAllMocks();
  enter.mockResolvedValue(response);
});
function mount(user: object | null = null) {
  const login = jest.fn();
  const logout = jest.fn().mockResolvedValue(undefined);
  render(
    <MemoryRouter>
      <AuthContext.Provider value={{ user, loading: false, login, logout } as any}>
        <DemoEntry />
      </AuthContext.Provider>
    </MemoryRouter>
  );
  return { login, logout };
}
it('enters automatically without presenting or submitting a password', async () => {
  const { login } = mount();
  await waitFor(() => expect(login).toHaveBeenCalled());
  expect(enter).toHaveBeenCalledTimes(1);
  expect(login.mock.calls[0][0].user.demo_visitor).toBe(true);
  expect(screen.queryByLabelText('Password')).not.toBeInTheDocument();
});
it('does not replace an existing account until the visitor chooses to switch', async () => {
  const { logout, login } = mount({ employee_id: 1, restaurant_id: 1 });
  expect(enter).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button', { name: 'Switch to demo' }));
  await waitFor(() => expect(login).toHaveBeenCalled());
  expect(logout).toHaveBeenCalledTimes(1);
});
it('shows retry when the demo is unavailable', async () => {
  enter.mockRejectedValueOnce(new Error('Unavailable'));
  mount();
  expect(await screen.findByRole('alert')).toHaveTextContent('temporarily unavailable');
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
  await waitFor(() => expect(enter).toHaveBeenCalledTimes(2));
});
