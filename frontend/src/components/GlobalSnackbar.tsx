import { useCallback } from 'react';
import { useUIStore } from '../stores/uiStore';
import { Toast } from '../ui/controls';

export default function GlobalSnackbar() {
  const { snackbar, closeSnackbar } = useUIStore();
  const close = useCallback(() => closeSnackbar(), [closeSnackbar]);
  return snackbar.open ? (
    <Toast message={snackbar.message} tone={snackbar.severity} onClose={close} />
  ) : null;
}
