import { useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { createWasteLog, getWasteLogs } from '../../../api/prep';
import type { CreateWasteLogRequest, WasteLog } from '../../../interfaces/prep';
import { useBatchRecipes, useIngredients } from './useBatchRecipes';
import { wastePayload, type WasteDraft } from '../prepPayload';
interface Filters {
  start_date?: string;
  end_date?: string;
  waste_type?: string;
}
export function useWasteLogs(params: Filters) {
  const client = useQueryClient();
  const request = useRef<CreateWasteLogRequest | null>(null);
  const [locked, setLocked] = useState(false);
  const logs = useQuery<WasteLog[]>({
    queryKey: ['prep', 'wasteLogs', params],
    queryFn: () => getWasteLogs(params),
  });
  const ingredients = useIngredients();
  const batches = useBatchRecipes();
  const create = useMutation({
    mutationFn: createWasteLog,
    onSuccess: () =>
      Promise.all(
        [
          ['prep'],
          ['inventory'],
          ['ingredients_stock_levels'],
          ['alerts'],
          ['activeAlertCount'],
        ].map(queryKey => client.invalidateQueries({ queryKey }))
      ),
  });
  const submit = async (draft: WasteDraft) => {
    // An uncertain network result must retry the original body and request key.
    // Keep the form locked until confirmed or the operator explicitly abandons it.
    const body = request.current ?? { ...wastePayload(draft), request_key: crypto.randomUUID() };
    request.current = body;
    setLocked(true);
    try {
      await create.mutateAsync(body);
      request.current = null;
      setLocked(false);
    } catch (error) {
      const status = (error as { response?: { status?: number } })?.response?.status;
      if (status >= 400 && status < 500) {
        request.current = null;
        setLocked(false);
      }
      throw error;
    }
  };
  return {
    logs,
    ingredients,
    batches,
    submit,
    pending: create.isPending,
    locked,
    resetRequest: () => {
      request.current = null;
      setLocked(false);
    },
    retry: () => Promise.all([logs.refetch(), ingredients.refetch(), batches.refetch()]),
  };
}
