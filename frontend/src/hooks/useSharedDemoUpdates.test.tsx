import { act, fireEvent, render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query';
import useSharedDemoUpdates from './useSharedDemoUpdates';

let value: string;
const clients: QueryClient[] = [];
function Visitor({ id }: { id: string }) {
  const query = useQuery({ queryKey: ['shared-record'], queryFn: async () => value });
  useSharedDemoUpdates(true, '/inventory/table');
  return (
    <>
      <span data-testid={id}>{query.data}</span>
      <form aria-label={'Editor ' + id}>
        <input aria-label={'Draft ' + id} defaultValue="" />
      </form>
    </>
  );
}
afterEach(() => {
  clients.forEach(client => client.clear());
  clients.length = 0;
  jest.useRealTimers();
});
it('updates two independent visitors without page reload and preserves an unsaved form', async () => {
  jest.useFakeTimers();
  value = 'before';
  const a = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const b = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  clients.push(a, b);
  // Mount visitors separately, just as separate browsers have separate caches and DOMs.
  const { unmount } = render(
    <QueryClientProvider client={a}>
      <Visitor id="a" />
    </QueryClientProvider>
  );
  await act(async () => {
    await jest.advanceTimersByTimeAsync(1);
  });
  expect(screen.getByTestId('a')).toHaveTextContent('before');
  value = 'another visitor changed it';
  await act(async () => {
    await jest.advanceTimersByTimeAsync(10000);
  });
  expect(screen.getByTestId('a')).toHaveTextContent('another visitor changed it');
  unmount();
  render(
    <QueryClientProvider client={b}>
      <Visitor id="b" />
    </QueryClientProvider>
  );
  await act(async () => {
    await jest.advanceTimersByTimeAsync(1);
  });
  fireEvent.change(screen.getByLabelText('Draft b'), { target: { value: 'unfinished work' } });
  value = 'new server value';
  await act(async () => {
    await jest.advanceTimersByTimeAsync(10000);
  });
  expect(screen.getByTestId('b')).toHaveTextContent('another visitor changed it');
  expect(screen.getByLabelText('Draft b')).toHaveValue('unfinished work');
  fireEvent.reset(screen.getByRole('form', { name: 'Editor b' }));
  await act(async () => {
    await jest.advanceTimersByTimeAsync(10000);
  });
  expect(screen.getByTestId('b')).toHaveTextContent('new server value');
});
