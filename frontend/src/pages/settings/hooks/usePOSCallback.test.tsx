import { StrictMode, type PropsWithChildren } from 'react';
import { renderHook, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { usePOSCallback } from './usePOSCallback';
import { completePOSOAuth } from '../../../api/settings';
jest.mock('../../../api/settings', () => ({ completePOSOAuth: jest.fn() }));
const complete = completePOSOAuth as jest.MockedFunction<typeof completePOSOAuth>;
function setup() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return renderHook(usePOSCallback, {
    wrapper: ({ children }: PropsWithChildren) => (
      <StrictMode>
        <QueryClientProvider client={client}>{children}</QueryClientProvider>
      </StrictMode>
    ),
  });
}
beforeEach(() => {
  sessionStorage.clear();
  complete.mockReset();
});
it('rejects an unverified callback without exchanging a code', async () => {
  window.history.replaceState(null, '', '/settings/pos-callback?state=wrong&code=private-code');
  sessionStorage.setItem('pos_oauth_state', 'expected');
  sessionStorage.setItem('pos_oauth_provider', 'square');
  const { result } = setup();
  await waitFor(() => expect(result.current.status).toBe('error'));
  expect(complete).not.toHaveBeenCalled();
  expect(window.location.search).toBe('');
  expect(sessionStorage.getItem('pos_oauth_state')).toBeNull();
});
it('exchanges a verified code only once under strict effects and clears URL secrets', async () => {
  window.history.replaceState(null, '', '/settings/pos-callback?state=expected&code=private-code');
  sessionStorage.setItem('pos_oauth_state', 'expected');
  sessionStorage.setItem('pos_oauth_provider', 'square');
  complete.mockResolvedValue({ success: true, provider: 'square' });
  const { result } = setup();
  await waitFor(() => expect(result.current.status).toBe('success'));
  expect(complete).toHaveBeenCalledTimes(1);
  expect(complete).toHaveBeenCalledWith({
    provider: 'square',
    code: 'private-code',
    redirect_uri: 'http://localhost/settings/pos-callback',
  });
  expect(window.location.search).toBe('');
});
