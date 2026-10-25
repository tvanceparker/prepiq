// Ensure MUI theme typings include palette extensions used in the app
import '@mui/material/styles/createPalette';

declare module '@mui/material/styles/createPalette' {
  interface TypeBackground {
    sticky?: string;
  }
}
