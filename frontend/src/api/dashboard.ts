import { api, get, post, put, del } from './index';
import { downloadFile } from './download';
import type {
  DailyOverviewDTO,
  MenuItemDTO,
  EodSalesEntriesInDTO,
  SalesConflictOutDTO,
  SalesUploadResponseDTO,
} from '../interfaces/dashboardInterfaceFrontend';
import type { QuickAnalyticsData } from '../interfaces/quickAnalytics';
import type { ProDailyOverviewData } from '../interfaces/proDailyOverview';

export const getDailyOverview = () => get<DailyOverviewDTO>('/dashboard/daily_overview');

export const getMenuItems = () => get<MenuItemDTO[]>('/dashboard/list_menu_items');
export const createMenuItem = (data: Partial<MenuItemDTO>) =>
  post('/dashboard/create_menu_item', data);
export const updateMenuItem = (menuItemId: number | string, data: Partial<MenuItemDTO>) =>
  put(`/dashboard/update/${menuItemId}`, data);
export const deleteMenuItem = (menuItemId: number | string) =>
  del(`/dashboard/delete/${menuItemId}`);

export const uploadMenuCSV = async (file: File): Promise<MenuItemDTO[]> => {
  const data = new FormData();
  data.append('file', file);
  return (await api.post<MenuItemDTO[]>('/dashboard/upload-csv', data)).data;
};

export const downloadSalesTemplate = (defaultDate?: string) => {
  const day = defaultDate?.split('T')[0] || new Date().toISOString().slice(0, 10);
  return downloadFile('/dashboard/sales-upload-template', `sale_template_${day}.xlsx`,
    defaultDate ? { default_date: defaultDate } : undefined);
};

export const uploadSalesData = async (
  file: File, overwrite = false
): Promise<SalesUploadResponseDTO> => {
  const data = new FormData();
  data.append('file', file);
  data.append('overwrite', String(overwrite));
  return (await api.post<SalesUploadResponseDTO>('/dashboard/upload-sales-data', data)).data;
};

export const uploadSalesManual = (payload: EodSalesEntriesInDTO) =>
  post<SalesUploadResponseDTO>('/dashboard/upload-sales-manual', payload);

export const checkSalesExist = (sale_date: string, channels?: Array<string | null>) => {
  const params = new URLSearchParams({ sale_date });
  if (channels && channels.length)
    channels.forEach(ch => params.append('channels', ch === null ? 'null' : ch));
  const path = `/dashboard/sales-exist?${params.toString()}`;
  return get<SalesConflictOutDTO>(path);
};

export const getQuickAnalytics = (days: number = 7): Promise<QuickAnalyticsData> =>
  get<QuickAnalyticsData>(`/dashboard/quick-analytics?days=${days}`);

export const getProDailyOverview = (): Promise<ProDailyOverviewData> =>
  get<ProDailyOverviewData>('/dashboard/pro-overview');
