// src/api/config.ts
export const BASE_URL: string =
  process.env.REACT_APP_API_BASE_URL?.replace(/\/$/, '') ||
  `${window.location.protocol}//${window.location.hostname}:8000/api/v1`;
