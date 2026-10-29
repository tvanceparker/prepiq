import React, { PropsWithChildren } from 'react';
import { act, renderHook, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useEmployees } from './useEmployees';
import * as api from '../../../api/admin';

jest.mock('../../../api/admin', () => ({
  createEmployee: jest.fn(),
  updateEmployee: jest.fn(),
  disableEmployee: jest.fn(),
  getEmployees: jest.fn(),
  getRoles: jest.fn(),
}));

it('refreshes employees after creation without invalidating the independent roles query', async () => {
  const mocked = api as jest.Mocked<typeof api>;
  const employee = {
    employee_id: 7,
    name: 'Jordan',
    role_id: 1,
    username: 'jordan',
    email: 'jordan@example.test',
    phone: '',
    is_active: true,
  };
  mocked.getEmployees.mockResolvedValueOnce([]).mockResolvedValue([employee]);
  mocked.getRoles.mockResolvedValue([{ role_id: 1, name: 'Manager' }]);
  mocked.createEmployee.mockResolvedValue(employee);
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: Infinity } },
  });
  const Wrapper = ({ children }: PropsWithChildren) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
  const { result, unmount } = renderHook(() => useEmployees(), { wrapper: Wrapper });
  await waitFor(() => expect(result.current.loading).toBe(false));
  await act(async () => {
    await result.current.addEmployee({
      name: 'Jordan',
      role_id: 1,
      username: 'jordan',
      email: 'jordan@example.test',
      phone: '',
      pay_rate: null,
      employment_type: 'hourly',
      password: 'test-only-password',
    });
  });
  await waitFor(() => expect(result.current.employees).toEqual([employee]));
  expect(mocked.getEmployees).toHaveBeenCalledTimes(2);
  expect(mocked.getRoles).toHaveBeenCalledTimes(1);
  unmount();
  client.clear();
});
