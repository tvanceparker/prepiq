import React, { useContext, useEffect, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { Typography, TextField, Button, Paper, Alert, Box } from '@mui/material';
import { useLoginForm } from './hooks/useLoginForm';
import { AuthContext } from '../../contexts/AuthContext';

export default function Login(): JSX.Element {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const { handleLogin, loading, errorMsg } = useLoginForm();
  const { token } = useContext(AuthContext);
  const location = useLocation();
  const navigate = useNavigate();
  const from = (
    location.state as { from?: { pathname?: string; search?: string; hash?: string } } | null
  )?.from;
  const pathname = from?.pathname;
  const destination =
    pathname?.startsWith('/') && !pathname.startsWith('//') && pathname !== '/login'
      ? `${pathname}${from?.search ?? ''}${from?.hash ?? ''}`
      : '/dashboard/daily-overview';

  useEffect(() => {
    if (token) navigate(destination, { replace: true });
  }, [token, destination, navigate]);

  const onSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!loading) void handleLogin(username, password);
  };

  return (
    <Box
      sx={{
        minHeight: '100vh',
        bgcolor: 'background.default',
        display: 'flex',
        justifyContent: 'center',
        alignItems: 'center',
        px: 2,
      }}
    >
      <Paper
        elevation={6}
        sx={{
          p: 4,
          maxWidth: 400,
          width: '100%',
          borderRadius: 2,
          bgcolor: 'background.paper',
          boxShadow: theme => theme.shadows[6],
        }}
      >
        <Typography variant="h5" component="h1" sx={{ mb: 3, fontWeight: 'bold' }}>
          Login to PrepIQ
        </Typography>
        <Box component="form" onSubmit={onSubmit} sx={{ mt: 1 }}>
          <TextField
            label="Username"
            fullWidth
            required
            margin="normal"
            value={username}
            onChange={event => setUsername(event.target.value)}
            autoComplete="username"
          />
          <TextField
            label="Password"
            fullWidth
            required
            margin="normal"
            type="password"
            value={password}
            onChange={event => setPassword(event.target.value)}
            autoComplete="current-password"
          />
          {errorMsg && (
            <Alert severity="error" sx={{ mt: 1 }}>
              {errorMsg}
            </Alert>
          )}
          <Button
            type="submit"
            fullWidth
            variant="contained"
            disabled={loading}
            sx={{ mt: 3, py: 1.5, fontWeight: 600 }}
          >
            {loading ? 'Logging in...' : 'Login'}
          </Button>
        </Box>
      </Paper>
    </Box>
  );
}
