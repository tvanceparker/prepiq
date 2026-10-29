import { useEffect, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { completePOSOAuth } from '../../../api/settings';
import { getErrorMessage } from '../../../utils/errors';

export function usePOSCallback() {
  const client = useQueryClient();
  const request = useRef<Promise<unknown> | null>(null);
  const [status, setStatus] = useState<'pending' | 'success' | 'error'>('pending');
  const [message, setMessage] = useState('Completing the POS connection…');
  useEffect(() => {
    let active = true;
    if (!request.current) {
      const params = new URLSearchParams(window.location.search);
      const expected = sessionStorage.getItem('pos_oauth_state');
      const provider = sessionStorage.getItem('pos_oauth_provider');
      sessionStorage.removeItem('pos_oauth_state');
      sessionStorage.removeItem('pos_oauth_provider');
      window.history.replaceState(window.history.state, '', window.location.pathname);
      request.current = (async () => {
        if (!expected || params.get('state') !== expected || provider !== 'square')
          throw new Error(
            'This connection request expired or could not be verified. Start the connection again.'
          );
        if (params.has('error')) throw new Error('POS authorization was cancelled.');
        const code = params.get('code');
        if (!code)
          throw new Error('No authorization code was returned. Start the connection again.');
        const result = await completePOSOAuth({
          provider,
          code,
          redirect_uri: `${window.location.origin}/settings/pos-callback`,
        });
        if (!result.success) throw new Error('The POS connection could not be completed.');
        await client.invalidateQueries({ queryKey: ['posSettings'] });
        await client.invalidateQueries({ queryKey: ['posStatus'] });
      })();
    }
    request.current.then(
      () => {
        if (active) {
          setStatus('success');
          setMessage('POS connected. Review your integration settings to synchronize sales.');
        }
      },
      error => {
        if (active) {
          setStatus('error');
          setMessage(getErrorMessage(error));
        }
      }
    );
    return () => {
      active = false;
    };
  }, [client]);
  return { status, message };
}
