import { useBatchRecipes } from './useBatchRecipes';
import {
  usePrepSchedules,
  usePrepRecommendations,
  useCreatePrepSchedule,
  useUpdatePrepSchedule,
} from './usePrepSchedule';
import { prepCreatePayload, prepUpdatePayload } from '../prepPayload';
export function usePrepScheduleWorkspace() {
  const batches = useBatchRecipes();
  const schedules = usePrepSchedules();
  const recommendations = usePrepRecommendations();
  const create = useCreatePrepSchedule();
  const update = useUpdatePrepSchedule();
  return {
    batches,
    schedules,
    recommendations,
    pending: create.loading || update.loading,
    create: (id: number, date: string, quantity: string) =>
      create.create(prepCreatePayload(id, date, quantity)),
    update: (id: number, status: 'in_progress' | 'completed', time: string, count: string) =>
      update.update(prepUpdatePayload(id, status, time, count)),
    retry: () => Promise.all([batches.refetch(), schedules.refetch(), recommendations.refetch()]),
  };
}
