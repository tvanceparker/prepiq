import AsyncStorage from '@react-native-async-storage/async-storage';

type UnauthorizedHandler = () => Promise<void> | void;

let unauthorizedHandler: UnauthorizedHandler | null = null;
let sessionVersion = 0;

export function getAuthSessionVersion() {
  return sessionVersion;
}

export function registerUnauthorizedHandler(handler: UnauthorizedHandler) {
  unauthorizedHandler = handler;

  return () => {
    if (unauthorizedHandler === handler) {
      unauthorizedHandler = null;
    }
  };
}

export async function clearStoredAuthSession() {
  sessionVersion += 1;
  await Promise.all([
    AsyncStorage.removeItem('token'),
    AsyncStorage.removeItem('tier'),
    AsyncStorage.removeItem('user'),
  ]);
}

export async function handleUnauthorizedSession(expectedVersion = sessionVersion) {
  if (expectedVersion !== sessionVersion) return;
  const clearedVersion = sessionVersion + 1;
  await clearStoredAuthSession();

  if (sessionVersion === clearedVersion && unauthorizedHandler) {
    await unauthorizedHandler();
  }
}
