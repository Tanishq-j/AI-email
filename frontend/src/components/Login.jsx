import React, { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';
import toast from 'react-hot-toast';

const Login = () => {
  const navigate = useNavigate();
  const { login, isAuthenticated, user } = useAuth();
  const [loading, setLoading] = useState(false);
  const exchangingRef = useRef(false);

  useEffect(() => {
    if (isAuthenticated) {
      if (user?.is_superadmin) {
        navigate('/admin');
      } else {
        navigate('/dashboard/inbox');
      }
      return;
    }

    const urlParams = new URLSearchParams(window.location.search);
    const code = urlParams.get('code');

    if (code && !exchangingRef.current) {
      exchangingRef.current = true;
      window.history.replaceState({}, document.title, '/login');
      handleGoogleLogin(code);
    }
  }, [isAuthenticated, user]);

  const handleGoogleLogin = async (code) => {
    setLoading(true);
    const result = await login(code);

    if (result.success) {
      if (result.status === 'authenticated') {
        toast.success('Login successful');
        if (result.user?.is_superadmin) {
          navigate('/admin');
        } else {
          navigate('/dashboard/inbox');
        }
      } else if (result.status === 'pending_approval' || result.status === 'rejected') {
        navigate('/pending-approval');
      }
    } else {
      if (result.status === 'suspended') {
        navigate('/suspended');
      } else {
        toast.error(result.error || 'Authentication failed');
      }
    }
    setLoading(false);
  };

  const initiateGoogleLogin = () => {
    const clientId = import.meta.env.VITE_GOOGLE_SIGNIN_CLIENT_ID || import.meta.env.VITE_GOOGLE_CLIENT_ID || 'YOUR_GOOGLE_CLIENT_ID';
    const redirectUri = encodeURIComponent(window.location.origin + '/login');
    const scope = encodeURIComponent('openid email profile');

    const authUrl = `https://accounts.google.com/o/oauth2/v2/auth?` +
      `client_id=${clientId}&` +
      `redirect_uri=${redirectUri}&` +
      `response_type=code&` +
      `scope=${scope}&` +
      `access_type=offline&` +
      `prompt=consent`;

    window.location.href = authUrl;
  };

  return (
    <div style={{
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      minHeight: '100vh',
      background: 'var(--bg)',
      padding: '24px'
    }}>
      <div style={{
        background: 'var(--surface)',
        border: '1px solid var(--border)',
        padding: '36px 32px',
        borderRadius: '8px',
        maxWidth: '420px',
        width: '100%',
        boxShadow: '0 2px 8px rgba(0, 0, 0, 0.06)'
      }}>
        {/* Brand header */}
        <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '24px' }}>
          <img src="/logo.png" height={32} width={32} alt="Maileo Logo" style={{ borderRadius: '6px' }} />
          <div>
            <div style={{ fontWeight: 700, fontSize: '15px', color: 'var(--text)' }}>Maileo</div>
            <div style={{ fontSize: '12px', color: 'var(--text-3)' }}>Autonomous Email Operations</div>
          </div>
        </div>

        <h1 style={{
          fontSize: '20px',
          fontWeight: 700,
          color: 'var(--text)',
          marginBottom: '8px',
          letterSpacing: '-0.01em'
        }}>
          Sign in to your account
        </h1>

        {/* Short copy requirement: Spec 01a §6.1 */}
        <p style={{
          fontSize: '13px',
          color: 'var(--text-2)',
          lineHeight: '1.5',
          marginBottom: '24px'
        }}>
          Access is by approval. After signing in you'll see your request status.
        </p>

        <button
          onClick={initiateGoogleLogin}
          disabled={loading}
          style={{
            width: '100%',
            padding: '11px 16px',
            border: '1px solid var(--border)',
            borderRadius: '6px',
            background: 'var(--surface2)',
            color: 'var(--text)',
            fontSize: '13.5px',
            fontWeight: 600,
            cursor: loading ? 'not-allowed' : 'pointer',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            gap: '12px',
            transition: 'background 0.15s ease',
            opacity: loading ? 0.7 : 1
          }}
        >
          <svg width="18" height="18" viewBox="0 0 24 24">
            <path
              fill="#4285F4"
              d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
            />
            <path
              fill="#34A853"
              d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
            />
            <path
              fill="#FBBC05"
              d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z"
            />
            <path
              fill="#EA4335"
              d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z"
            />
          </svg>
          {loading ? 'Authenticating with Google...' : 'Continue with Google'}
        </button>

        <div style={{
          marginTop: '24px',
          paddingTop: '16px',
          borderTop: '1px solid var(--border)',
          fontSize: '11.5px',
          color: 'var(--text-3)',
          textAlign: 'center'
        }}>
          Single-tenant & multi-tenant enterprise email assistant.
        </div>
      </div>
    </div>
  );
};

export default Login;
