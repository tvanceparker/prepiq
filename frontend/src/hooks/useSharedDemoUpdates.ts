import { useEffect, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';

/** Refresh shared server data without replacing an unsaved form or cancelling its requests. */
export default function useSharedDemoUpdates(enabled: boolean, pathname: string) {
  const client = useQueryClient();
  const dirty = useRef<'form' | 'dialog' | null>(null);
  const [paused, setPaused] = useState(false);
  useEffect(() => {
    dirty.current = null;
    setPaused(false);
  }, [pathname]);
  useEffect(() => {
    if (!enabled) return;
    const markDirty = (event: Event) => {
      if (!(event.target instanceof HTMLElement)) return;
      if (event.target.closest('[role="dialog"]')) dirty.current = 'dialog';
      else if (event.target.closest('form')) dirty.current = 'form';
      if (dirty.current) setPaused(true);
    };
    const reset = () => {
      dirty.current = null;
      setPaused(false);
    };
    const unsubscribe = client.getMutationCache().subscribe(event => {
      if (event.type === 'updated' && event.mutation.state.status === 'success') reset();
    });
    const refresh = () => {
      const dialog = document.querySelector('[role="dialog"]');
      if (dirty.current === 'dialog' && !dialog) reset();
      if (document.visibilityState === 'hidden' || dirty.current || dialog || client.isMutating())
        return;
      void client.refetchQueries({ type: 'active' }, { cancelRefetch: false });
    };
    document.addEventListener('input', markDirty, true);
    document.addEventListener('change', markDirty, true);
    document.addEventListener('reset', reset, true);
    window.addEventListener('focus', refresh);
    document.addEventListener('visibilitychange', refresh);
    const timer = window.setInterval(refresh, 10000);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener('input', markDirty, true);
      document.removeEventListener('change', markDirty, true);
      document.removeEventListener('reset', reset, true);
      window.removeEventListener('focus', refresh);
      document.removeEventListener('visibilitychange', refresh);
      unsubscribe();
    };
  }, [enabled, client]);
  return paused;
}
