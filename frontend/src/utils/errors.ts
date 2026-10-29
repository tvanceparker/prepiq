export function getErrorMessage(
  error: unknown,
  fallback = 'The operation could not be completed.'
): string {
  const candidate = error as {
    response?: { data?: { detail?: unknown } };
    message?: unknown;
  } | null;
  if (typeof candidate?.response?.data?.detail === 'string') return candidate.response.data.detail;
  return typeof candidate?.message === 'string' ? candidate.message : fallback;
}
