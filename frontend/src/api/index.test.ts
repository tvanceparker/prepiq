import axios, { AxiosError, AxiosHeaders, type InternalAxiosRequestConfig } from 'axios';
import { api } from './index';
import { clearAuthSession, getAccessToken, getSessionVersion, storeAuthSession } from './session';
import { login, logout } from './auth';
import { downloadFile, downloadFilename } from './download';
import { uploadMenuCSV, uploadSalesData } from './dashboard';

jest.mock('axios', () => jest.requireActual('axios/dist/node/axios.cjs'));

function response(config: InternalAxiosRequestConfig, data: unknown = {}, status = 200) {
  return { config, data, status, statusText: String(status), headers: new AxiosHeaders() };
}
function unauthorized(config: InternalAxiosRequestConfig) {
  return new AxiosError(
    'Unauthorized',
    'ERR_BAD_REQUEST',
    config,
    undefined,
    response(config, {}, 401)
  );
}
function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>(done => {
    resolve = done;
  });
  return { promise, resolve };
}

beforeEach(() => {
  jest.restoreAllMocks();
  localStorage.clear();
  clearAuthSession();
  storeAuthSession('old-token', 'full', { restaurant_id: 1, employee_id: 1 });
});

test('concurrent 401s share refresh, then retry with the new credentials', async () => {
  const pending = deferred<any>();
  const refresh = jest.spyOn(axios, 'post').mockReturnValue(pending.promise);
  const calls: string[] = [];
  api.defaults.adapter = async config => {
    const token = String(config.headers.get('Authorization'));
    calls.push(token);
    if (token === 'Bearer old-token') throw unauthorized(config);
    return response(config, { ok: true });
  };
  const first = api.get('/inventory/table');
  const second = api.get('/menu/items');
  await new Promise(resolve => setTimeout(resolve, 0));
  expect(refresh).toHaveBeenCalledTimes(1);
  pending.resolve({ data: { access_token: 'new-token' } });
  await expect(Promise.all([first, second])).resolves.toHaveLength(2);
  expect(calls).toEqual([
    'Bearer old-token',
    'Bearer old-token',
    'Bearer new-token',
    'Bearer new-token',
  ]);
});

test('a refresh completing after logout cannot restore the session', async () => {
  const pending = deferred<any>();
  jest.spyOn(axios, 'post').mockReturnValue(pending.promise);
  api.defaults.adapter = async config => {
    throw unauthorized(config);
  };
  const request = api.get('/inventory/table').catch(error => error);
  await new Promise(resolve => setTimeout(resolve, 0));
  clearAuthSession();
  pending.resolve({ data: { access_token: 'too-late' } });
  await request;
  expect(localStorage.getItem('token')).toBeNull();
});

test('old responses and retries cannot cross an account switch', async () => {
  const pending = deferred<any>();
  const adapter = jest.fn(async (config: InternalAxiosRequestConfig) => {
    await pending.promise;
    return response(config, { restaurant: 1 });
  });
  api.defaults.adapter = adapter;
  const request = api.get('/inventory/table').catch(error => error);
  await new Promise(resolve => setTimeout(resolve, 0));
  storeAuthSession('tenant-two', 'basic', { restaurant_id: 2, employee_id: 2 });
  pending.resolve(undefined);
  expect(axios.isCancel(await request)).toBe(true);
  expect(adapter).toHaveBeenCalledTimes(1);
});

test('failed refresh clears auth keys while preserving unrelated local settings', async () => {
  localStorage.setItem('unrelated', 'keep');
  jest.spyOn(axios, 'post').mockRejectedValue(new Error('No refresh'));
  api.defaults.adapter = async config => {
    throw unauthorized(config);
  };
  await expect(api.get('/inventory/table')).rejects.toBeInstanceOf(Error);
  expect(localStorage.getItem('token')).toBeNull();
  expect(localStorage.getItem('user')).toBeNull();
  expect(localStorage.getItem('unrelated')).toBe('keep');
});

test('login errors do not attempt refresh or erase an existing session', async () => {
  const refresh = jest.spyOn(axios, 'post');
  api.defaults.adapter = async config => {
    throw unauthorized(config);
  };
  await expect(api.post('/auth/login', new URLSearchParams())).rejects.toBeInstanceOf(Error);
  expect(refresh).not.toHaveBeenCalled();
  expect(localStorage.getItem('token')).toBe('old-token');
});

test('a rejected refreshed token expires the session after only one retry', async () => {
  const refresh = jest
    .spyOn(axios, 'post')
    .mockResolvedValue({ data: { access_token: 'still-invalid' } });
  const adapter = jest.fn(async (config: InternalAxiosRequestConfig) => {
    throw unauthorized(config);
  });
  api.defaults.adapter = adapter;
  await expect(api.get('/inventory/table')).rejects.toBeInstanceOf(Error);
  expect(refresh).toHaveBeenCalledTimes(1);
  expect(adapter).toHaveBeenCalledTimes(2);
  expect(localStorage.getItem('token')).toBeNull();
});

test('multipart uploads use the same authenticated client and preserve form fields', async () => {
  const sent: InternalAxiosRequestConfig[] = [];
  api.defaults.adapter = async config => {
    sent.push(config);
    return response(config, []);
  };
  const file = new File(['name,price'], 'menu.csv', { type: 'text/csv' });
  await uploadMenuCSV(file);
  await uploadSalesData(file, true);
  expect(sent.map(config => config.headers.get('Authorization'))).toEqual([
    'Bearer old-token',
    'Bearer old-token',
  ]);
  expect(sent[0].data.get('file')).toBe(file);
  expect(sent[1].data.get('overwrite')).toBe('true');
  expect(sent[0].headers.getContentType()).not.toBe('application/json');
});

test('downloads retain blobs and encoded response filenames', async () => {
  const blob = new Blob(['spreadsheet']);
  api.defaults.adapter = async config => ({
    ...response(config, blob),
    headers: new AxiosHeaders({
      'content-disposition': "attachment; filename*=UTF-8''sales%20report.xlsx",
    }),
  });
  await expect(downloadFile('/sales/export', 'fallback.xlsx')).resolves.toEqual({
    blob,
    filename: 'sales report.xlsx',
  });
  expect(downloadFilename('attachment; filename="sales.xlsx"; size=100', 'fallback')).toBe(
    'sales.xlsx'
  );
  expect(downloadFilename("attachment; filename*=UTF-8''%invalid", 'fallback')).toBe('fallback');
});

test('a storage event from another tab invalidates outstanding session work', () => {
  const version = getSessionVersion();
  localStorage.removeItem('token');
  window.dispatchEvent(new StorageEvent('storage', { key: 'token', storageArea: localStorage }));
  expect(getSessionVersion()).toBeGreaterThan(version);
});

function switchAccountBeforeStorageEvent() {
  localStorage.setItem(
    'prepiq.auth',
    JSON.stringify({
      id: 'another-tab-session',
      token: 'other-account',
      tier: 'full',
      user: { restaurant_id: 2, employee_id: 2 },
    })
  );
}

test('a foreign-tab switch cannot replay a mutation before its storage event arrives', async () => {
  const pending = deferred<void>();
  const adapter = jest.fn(async (config: InternalAxiosRequestConfig) => {
    await pending.promise;
    throw unauthorized(config);
  });
  api.defaults.adapter = adapter;
  const request = api.patch('/inventory/adjust', { quantity: 5 }).catch(error => error);
  await new Promise(resolve => setTimeout(resolve, 0));
  switchAccountBeforeStorageEvent();
  pending.resolve();
  expect(axios.isCancel(await request)).toBe(true);
  expect(adapter).toHaveBeenCalledTimes(1);
  expect(getAccessToken()).toBe('other-account');
});

test('a foreign-tab switch cannot be overwritten by an old refresh', async () => {
  const pending = deferred<any>();
  jest.spyOn(axios, 'post').mockReturnValue(pending.promise);
  api.defaults.adapter = async config => {
    throw unauthorized(config);
  };
  const request = api.get('/inventory/table').catch(error => error);
  await new Promise(resolve => setTimeout(resolve, 0));
  switchAccountBeforeStorageEvent();
  pending.resolve({ data: { access_token: 'old-account-refreshed' } });
  await request;
  expect(getAccessToken()).toBe('other-account');
});

test('new login waits for pending logout cookie responses', async () => {
  const pending = deferred<any>();
  jest.spyOn(axios, 'post').mockReturnValue(pending.promise);
  const adapter = jest.fn(async (config: InternalAxiosRequestConfig) => response(config, {}));
  api.defaults.adapter = adapter;
  const signingOut = logout('old-token');
  const signingIn = login('second-account', 'password');
  await new Promise(resolve => setTimeout(resolve, 0));
  expect(adapter).not.toHaveBeenCalled();
  pending.resolve({ data: {} });
  await Promise.all([signingOut, signingIn]);
  expect(adapter).toHaveBeenCalledTimes(1);
});

test('another tab has its own refresh even before its storage event arrives', async () => {
  const oldRefresh = deferred<any>();
  const refresh = jest
    .spyOn(axios, 'post')
    .mockReturnValueOnce(oldRefresh.promise)
    .mockResolvedValueOnce({ data: { access_token: 'other-account-refreshed' } });
  api.defaults.adapter = async config => {
    if (config.headers.get('Authorization') !== 'Bearer other-account-refreshed')
      throw unauthorized(config);
    return response(config, { restaurant_id: 2 });
  };
  const old = api.get('/inventory/table').catch(error => error);
  await new Promise(resolve => setTimeout(resolve, 0));
  switchAccountBeforeStorageEvent();
  await expect(api.get('/inventory/table')).resolves.toHaveProperty('data.restaurant_id', 2);
  expect(refresh).toHaveBeenCalledTimes(2);
  oldRefresh.resolve({ data: { access_token: 'old-account' } });
  await old;
  expect(getAccessToken()).toBe('other-account-refreshed');
});
