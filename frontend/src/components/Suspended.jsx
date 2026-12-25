import React from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';
import { ShieldAlert, LogOut } from 'lucide-react';

const Suspended = () => {
  const navigate = useNavigate();
  const { logout } = useAuth();

  const handleReturn = async () => {
    await logout();
    navigate('/login');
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
        borderRadius: '8px',
        maxWidth: '440px',
        width: '100%',
        padding: '36px 32px',
        boxShadow: '0 2px 8px rgba(0, 0, 0, 0.06)'
      }}>
        <div style={{
          width: 44,
          height: 44,
          borderRadius: '8px',
          background: 'rgba(239, 68, 68, 0.1)',
          color: '#ef4444',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          marginBottom: '16px'
        }}>
          <ShieldAlert size={24} />
        </div>

        <h1 style={{
          fontSize: '18px',
          fontWeight: 700,
          color: 'var(--text)',
          marginBottom: '8px'
        }}>
          Account Suspended
        </h1>

        <p style={{
          fontSize: '13.5px',
          color: 'var(--text-2)',
          lineHeight: '1.5',
          marginBottom: '24px'
        }}>
          Your access to Maileo has been suspended by a platform administrator. Please contact your organization owner or IT administrator for assistance.
        </p>

        <button
          onClick={handleReturn}
          style={{
            width: '100%',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            gap: '8px',
            padding: '10px 16px',
            background: 'var(--surface2)',
            border: '1px solid var(--border)',
            borderRadius: '6px',
            fontSize: '13px',
            fontWeight: 600,
            color: 'var(--text)',
            cursor: 'pointer'
          }}
        >
          <LogOut size={14} />
          Return to Sign In
        </button>
      </div>
    </div>
  );
};

export default Suspended;
