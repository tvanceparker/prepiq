import { useEffect, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import dayjs from 'dayjs';
import { finalizeEod, type FinalizeEodResponse } from '../../../api/eod';
import { getLastEodDate } from '../../../api/inventory';
import { useUIStore } from '../../../stores/uiStore';
export function useManualEodRun() {
  const showSnackbar = useUIStore(state => state.showSnackbar);
  const [eodDate, setEodDate] = useState(dayjs().format('YYYY-MM-DD'));
  const [forceRerun, setForceRerun] = useState(false);
  const [hasInitializedDate, setHasInitializedDate] = useState(false);
  const [launchSummary, setLaunchSummary] = useState<FinalizeEodResponse | null>(null);

  const { data: lastEodData } = useQuery({
    queryKey: ['settings_last_eod_date'],
    queryFn: getLastEodDate,
  });

  useEffect(() => {
    if (!hasInitializedDate && lastEodData?.last_eod_run_date) {
      setEodDate(lastEodData.last_eod_run_date);
      setHasInitializedDate(true);
    }
  }, [hasInitializedDate, lastEodData?.last_eod_run_date]);

  const finalizeMutation = useMutation({
    mutationFn: ({ selectedDate, force }: { selectedDate: string; force: boolean }) =>
      finalizeEod(selectedDate, force),
    onSuccess: response => {
      setForceRerun(false);
      setLaunchSummary(response);
      showSnackbar(
        response.run_mode === 'force_rerun'
          ? `Forced EOD rerun queued for ${response.run_date}.`
          : `Manual EOD queued for ${response.run_date}.`,
        'success'
      );
    },
    onError: (error: any) => {
      const message = error?.response?.data?.detail || error?.message || 'Unknown error';
      showSnackbar(`Failed to start EOD: ${message}`, 'error');
    },
  });

  const handleRun = async () => {
    if (!eodDate) {
      showSnackbar('Choose an EOD business date first.', 'warning');
      return;
    }

    finalizeMutation.mutate({ selectedDate: eodDate, force: forceRerun });
  };

  const lastEodDate = lastEodData?.last_eod_run_date ?? null;
  const isRerunDate = !!lastEodDate && eodDate === lastEodDate;
  const selectedIsHistorical = !!lastEodDate && dayjs(eodDate).isBefore(dayjs(lastEodDate), 'day');

  return {
    eodDate,
    setEodDate,
    setHasInitializedDate,
    forceRerun,
    setForceRerun,
    lastEodDate,
    isRerunDate,
    selectedIsHistorical,
    launchSummary,
    handleRun,
    pending: finalizeMutation.isPending,
    error: finalizeMutation.error,
  };
}
