import { File, Paths } from 'expo-file-system';
import { isAvailableAsync, shareAsync } from 'expo-sharing';

export interface DownloadFile {
  blob: Blob;
  filename: string;
}

/** Authenticated API bytes are shared from a temporary private cache file. */
export async function shareDownload({ blob, filename }: DownloadFile): Promise<void> {
  if (!(await isAvailableAsync())) throw new Error('File sharing is unavailable on this device.');
  const safeName =
    filename
      .split(/[\\/]/)
      .pop()
      ?.replace(/[\u0000-\u001f:]/g, '_') || 'download.xlsx';
  const file = new File(
    Paths.cache,
    `${Date.now()}-${Math.random().toString(36).slice(2)}-${safeName}`
  );
  try {
    // React Native's Blob does not implement arrayBuffer on every supported runtime.
    const buffer =
      typeof blob.arrayBuffer === 'function'
        ? await blob.arrayBuffer()
        : await new Promise<ArrayBuffer>((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () => resolve(reader.result as ArrayBuffer);
            reader.onerror = () =>
              reject(reader.error || new Error('Unable to read downloaded file.'));
            reader.readAsArrayBuffer(blob);
          });
    await file.write(new Uint8Array(buffer));
    await shareAsync(file.uri, {
      mimeType: blob.type || 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
      UTI: 'org.openxmlformats.spreadsheetml.sheet',
      dialogTitle: `Save or share ${safeName}`,
    });
  } finally {
    if (file.exists) file.delete();
  }
}
