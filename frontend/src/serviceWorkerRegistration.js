// Retire any worker installed by older releases. The current client does not use offline caching.
export function unregister() {
  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.getRegistration()
      .then(registration => registration?.unregister())
      .catch(() => {});
  }
}
