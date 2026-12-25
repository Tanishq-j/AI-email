import React, { createContext, useContext, useState, useEffect } from 'react';
import axios from 'axios';

const AuthContext = createContext(null);

const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000';

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};

export const AuthProvider = ({ children }) => {
  const devAutoLoginEnabled = import.meta.env.VITE_DEV_AUTO_LOGIN === 'true';
  const [user, setUser] = useState(() => {
    try {
      const raw = localStorage.getItem('user');
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  });
  const [accessToken, setAccessToken] = useState(() => {
    const tok = localStorage.getItem('access_token');
    if (tok) {
      axios.defaults.headers.common['Authorization'] = `Bearer ${tok}`;
    }
    return tok;
  });
  const [loading, setLoading] = useState(() => devAutoLoginEnabled && !localStorage.getItem('access_token'));
  const [pendingToken, setPendingToken] = useState(() => localStorage.getItem('pending_token'));

  const performDevAutoLogin = async () => {
    if (!devAutoLoginEnabled) return null;
    const res = await axios.post(`${API_BASE}/auth/dev-session`);
    if (res.data?.access_token && res.data?.user) {
      localStorage.setItem('access_token', res.data.access_token);
      localStorage.setItem('refresh_token', res.data.refresh_token);
      localStorage.setItem('user', JSON.stringify(res.data.user));
      axios.defaults.headers.common['Authorization'] = `Bearer ${res.data.access_token}`;
      setAccessToken(res.data.access_token);
      setUser(res.data.user);
      return res.data.access_token;
    }
    return null;
  };

  useEffect(() => {
    if (!devAutoLoginEnabled || accessToken || sessionStorage.getItem('dev_manual_logout') === '1') {
      setLoading(false);
      return;
    }
    performDevAutoLogin()
      .catch((err) => console.error('Dev auto-login failed:', err))
      .finally(() => setLoading(false));
  }, []);

  // Ensure every axios request carries the latest access_token from state or localStorage
  useEffect(() => {
    const reqInterceptor = axios.interceptors.request.use((config) => {
      const tok = localStorage.getItem('access_token');
      if (tok && !config.headers['Authorization']) {
        config.headers['Authorization'] = `Bearer ${tok}`;
      }
      return config;
    });
    return () => axios.interceptors.request.eject(reqInterceptor);
  }, []);

  // Configure axios to include auth header
  useEffect(() => {
    if (accessToken) {
      axios.defaults.headers.common['Authorization'] = `Bearer ${accessToken}`;
    } else {
      delete axios.defaults.headers.common['Authorization'];
    }
  }, [accessToken]);

  // Axios response interceptor to handle account suspension and token refresh
  useEffect(() => {
    const interceptor = axios.interceptors.response.use(
      (response) => response,
      async (error) => {
        // Immediate suspension detection (Spec 01a §11.5)
        if (error.response?.status === 403 && error.response?.data?.detail === 'ACCOUNT_SUSPENDED') {
          logout();
          window.location.href = '/suspended';
          return Promise.reject(error);
        }

        // Handle expired token refresh
        const originalRequest = error.config;
        if (
          error.response?.status === 401 &&
          !originalRequest?._retry &&
          !originalRequest?.url?.includes('/auth/refresh') &&
          !originalRequest?.url?.includes('/auth/logout')
        ) {
          originalRequest._retry = true;
          try {
            const refreshToken = localStorage.getItem('refresh_token');
            if (refreshToken) {
              const res = await axios.post(`${API_BASE}/auth/refresh`, { refresh_token: refreshToken });
              const newAccess = res.data.access_token;
              localStorage.setItem('access_token', newAccess);
              axios.defaults.headers.common['Authorization'] = `Bearer ${newAccess}`;
              setAccessToken(newAccess);
              originalRequest.headers['Authorization'] = `Bearer ${newAccess}`;
              return axios(originalRequest);
            }
          } catch (refreshErr) {
            if (devAutoLoginEnabled && sessionStorage.getItem('dev_manual_logout') !== '1') {
              try {
                const devTok = await performDevAutoLogin();
                if (devTok) {
                  originalRequest.headers['Authorization'] = `Bearer ${devTok}`;
                  return axios(originalRequest);
                }
              } catch {
                // fall through to logout
              }
            }
            await logout();
          }
        }

        return Promise.reject(error);
      }
    );

    return () => axios.interceptors.response.eject(interceptor);
  }, []);

  const login = async (googleCode) => {
    try {
      const redirectUri = window.location.origin + '/login';
      const response = await axios.post(`${API_BASE}/auth/google/login`, {
        code: googleCode,
        redirect_uri: redirectUri
      });

      const data = response.data;

      if (data.status === 'authenticated') {
        const { access_token, refresh_token, user: userData } = data;
        localStorage.setItem('access_token', access_token);
        localStorage.setItem('refresh_token', refresh_token);
        localStorage.setItem('user', JSON.stringify(userData));
        localStorage.removeItem('pending_token');

        setAccessToken(access_token);
        setUser(userData);
        setPendingToken(null);

        return { success: true, status: 'authenticated', user: userData };
      }

      if (data.status === 'pending_approval' || data.status === 'rejected') {
        const token = data.pending_token;
        if (token) {
          localStorage.setItem('pending_token', token);
          setPendingToken(token);
        }
        return {
          success: true,
          status: data.status,
          pendingToken: token,
          note: data.decision_note
        };
      }

      return { success: false, error: 'Unexpected login response' };
    } catch (error) {
      console.error('Login error:', error);
      const detail = error.response?.data?.detail;
      if (error.response?.status === 403 && detail === 'ACCOUNT_SUSPENDED') {
        return { success: false, status: 'suspended', error: 'ACCOUNT_SUSPENDED' };
      }
      return {
        success: false,
        error: detail || 'Login failed. Please try again.'
      };
    }
  };

  const checkSignupStatus = async () => {
    const token = pendingToken || localStorage.getItem('pending_token');
    if (!token) {
      return { status: 'not_found', decision_note: null };
    }

    try {
      const res = await axios.get(`${API_BASE}/api/v1/signup/status`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      return { status: res.data.status, decision_note: res.data.decision_note };
    } catch (error) {
      console.error('Status check error:', error);
      if (error.response?.status === 403 || error.response?.status === 401) {
        localStorage.removeItem('pending_token');
        setPendingToken(null);
        return { status: 'expired', error: 'Your session expired, please sign in again.' };
      }
      return { status: 'error', error: error.response?.data?.detail || 'Status check failed' };
    }
  };

  const logout = async () => {
    if (devAutoLoginEnabled) {
      sessionStorage.setItem('dev_manual_logout', '1');
    }
    const refreshToken = localStorage.getItem('refresh_token');
    localStorage.removeItem('access_token');
    localStorage.removeItem('refresh_token');
    localStorage.removeItem('user');
    localStorage.removeItem('pending_token');
    delete axios.defaults.headers.common['Authorization'];
    setAccessToken(null);
    setUser(null);
    setPendingToken(null);
    try {
      if (refreshToken) {
        await axios.post(`${API_BASE}/auth/logout`, { refresh_token: refreshToken });
      }
    } catch (error) {
      console.error('Logout error:', error);
    }
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        accessToken,
        pendingToken,
        loading,
        isAuthenticated: !!accessToken && !!user,
        isSuperadmin: !!user?.is_superadmin,
        login,
        logout,
        checkSignupStatus,
        apiBase: API_BASE
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};
