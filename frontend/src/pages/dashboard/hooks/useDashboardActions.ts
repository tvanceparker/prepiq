import { useState } from 'react';
import dayjs from 'dayjs';
import { useQueryClient } from '@tanstack/react-query';
import { downloadSalesTemplate } from '../../../api/dashboard';
import { useUIStore } from '../../../stores/uiStore';
import { useUploadSalesData } from './useUploadSalesData';

export function useDashboardActions() {
  const uploadState = useUploadSalesData();
  const queryClient = useQueryClient();
  const showToast = useUIStore(state => state.showSnackbar);
  const today = dayjs().format('YYYY-MM-DD');
  const [templateDate, setTemplateDate] = useState(today);
  const [downloading, setDownloading] = useState(false);
  const downloadTemplate = async () => {
    if (downloading) return;
    if (!templateDate || templateDate > today) {
      showToast('Choose a sales template date on or before today.', 'warning');
      return;
    }
    setDownloading(true);
    try {
      const { blob, filename } = await downloadSalesTemplate(templateDate);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
      showToast('Sales template downloaded.', 'success');
    } catch (error) {
      showToast(
        error instanceof Error ? error.message : 'The template could not be downloaded.',
        'error'
      );
    } finally {
      setDownloading(false);
    }
  };
  const upload = async (file: File, overwrite = false) => {
    const result = await uploadState.upload(file, overwrite);
    await queryClient.invalidateQueries({ queryKey: ['dashboard'] });
    return result;
  };
  return {
    ...uploadState,
    upload,
    today,
    templateDate,
    setTemplateDate,
    downloading,
    downloadTemplate,
  };
}
