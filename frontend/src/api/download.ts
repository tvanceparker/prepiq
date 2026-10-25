import { api } from './index';

export function downloadFilename(disposition: string | undefined, fallback: string): string {
  const encoded = disposition?.match(/filename\*=UTF-8''([^;\r\n]+)/i)?.[1];
  if (encoded) {
    try {
      return decodeURIComponent(encoded);
    } catch {
      return fallback;
    }
  }
  return disposition?.match(/filename="?([^";\r\n]+)"?/i)?.[1]?.trim() || fallback;
}

export async function downloadFile(
  endpoint: string,
  fallback: string,
  params?: Record<string, string>
) {
  const response = await api.get<Blob>(endpoint, { params, responseType: 'blob' });
  const disposition = response.headers['content-disposition'] as string | undefined;
  return { blob: response.data, filename: downloadFilename(disposition, fallback) };
}
