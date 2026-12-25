import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';
import { Clock, CheckCircle2, XCircle, RefreshCw, LogOut } from 'lucide-react';
import toast from 'react-hot-toast';

const PendingApproval = () => {
  const navigate = useNavigate();
  const { checkSignupStatus, logout } = useAuth();
  const [status, setStatus] = useState('loading');
  const [decisionNote, setDecisionNote] = useState(null);
  const [checking, setChecking] = useState(false);

  const fetchStatus = async () => {
    setChecking(true);
    const result = await checkSignupStatus();
    setChecking(false);

    if (result.status === 'expired') {
      setStatus('expired');
    } else if (result.status === 'not_found' || result.status === 'error') {
      setStatus('pending');
    } else {
      setStatus(result.status);
      setDecisionNote(result.decision_note);
    }
  };

  useEffect(() => {
    fetchStatus();
  }, []);

  const handleSignOut = async () => {
    await logout();
    navigate('/login');
  };

  const handleSignInAgain = async () => {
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
        maxWidth: '460px',
        width: '100%',
        padding: '36px 32px',
        boxShadow: '0 2px 8px rgba(0, 0, 0, 0.06)'
      }}>
        {/* Status Icon */}
        <div style={{ marginBottom: '16px' }}>
          {status === 'approved' && (
            <div style={{
              width: 44,
              height: 44,
              borderRadius: '8px',
              background: 'var(--primary-bg)',
              color: 'var(--primary)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center'
            }}>
              <CheckCircle2 size={24} />
            </div>
          )}
          {status === 'rejected' && (
            <div style={{
              width: 44,
              height: 44,
              borderRadius: '8px',
              background: 'rgba(239, 68, 68, 0.1)',
              color: '#ef4444',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center'
            }}>
              <XCircle size={24} />
            </div>
          )}
          {(status === 'pending' || status === 'loading') && (
            <div style={{
              width: 44,
              height: 44,
              borderRadius: '8px',
              background: 'rgba(217, 119, 6, 0.1)',
              color: 'var(--amber)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center'
            }}>
              <Clock size={24} />
            </div>
          )}
        </div>

        {/* Status Content */}
        {status === 'expired' ? (
          <div>
            <h1 style={{ fontSize: '18px', fontWeight: 700, color: 'var(--text)', marginBottom: '8px' }}>
              Session Expired
            </h1>
            <p style={{ fontSize: '13.5px', color: 'var(--text-2)', lineHeight: '1.5', marginBottom: '24px' }}>
              Your session expired, please sign in again.
            </p>
            <button
              onClick={handleSignInAgain}
              style={{
                width: '100%',
                padding: '10px 16px',
                background: 'var(--primary)',
                color: 'white',
                border: 'none',
                borderRadius: '6px',
                fontSize: '13.5px',
                fontWeight: 600,
                cursor: 'pointer'
              }}
            >
              Sign In Again
            </button>
          </div>
        ) : status === 'approved' ? (
          <div>
            <h1 style={{ fontSize: '18px', fontWeight: 700, color: 'var(--text)', marginBottom: '8px' }}>
              Access Request Approved
            </h1>
            <p style={{ fontSize: '13.5px', color: 'var(--text-2)', lineHeight: '1.5', marginBottom: '24px' }}>
              Approved — please sign in again to access your workspace.
            </p>
            <button
              onClick={handleSignInAgain}
              style={{
                width: '100%',
                padding: '10px 16px',
                background: 'var(--primary)',
                color: 'white',
                border: 'none',
                borderRadius: '6px',
                fontSize: '13.5px',
                fontWeight: 600,
                cursor: 'pointer'
              }}
            >
              Sign In to Maileo
            </button>
          </div>
        ) : status === 'rejected' ? (
          <div>
            <h1 style={{ fontSize: '18px', fontWeight: 700, color: 'var(--text)', marginBottom: '8px' }}>
              Access Request Not Approved
            </h1>
            <p style={{ fontSize: '13.5px', color: 'var(--text-2)', lineHeight: '1.5', marginBottom: '16px' }}>
              Your access request has been reviewed and was not approved at this time.
            </p>
            {decisionNote && (
              <div style={{
                background: 'var(--surface2)',
                border: '1px solid var(--border)',
                borderRadius: '6px',
                padding: '12px 14px',
                fontSize: '13px',
                color: 'var(--text-2)',
                marginBottom: '24px'
              }}>
                <div style={{ fontSize: '11px', fontWeight: 600, color: 'var(--text-3)', marginBottom: '4px' }}>
                  OPERATOR NOTE
                </div>
                {decisionNote}
              </div>
            )}
            <div style={{ display: 'flex', gap: '10px' }}>
              <button
                onClick={fetchStatus}
                disabled={checking}
                style={{
                  flex: 1,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  gap: '6px',
                  padding: '9px 14px',
                  background: 'var(--surface2)',
                  border: '1px solid var(--border)',
                  borderRadius: '6px',
                  fontSize: '13px',
                  color: 'var(--text)',
                  cursor: checking ? 'not-allowed' : 'pointer'
                }}
              >
                <RefreshCw size={14} className={checking ? 'animate-spin' : ''} />
                {checking ? 'Checking...' : 'Check again'}
              </button>
              <button
                onClick={handleSignOut}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '6px',
                  padding: '9px 14px',
                  background: 'transparent',
                  border: '1px solid var(--border)',
                  borderRadius: '6px',
                  fontSize: '13px',
                  color: 'var(--text-2)',
                  cursor: 'pointer'
                }}
              >
                <LogOut size={14} />
                Sign Out
              </button>
            </div>
          </div>
        ) : (
          <div>
            <h1 style={{ fontSize: '18px', fontWeight: 700, color: 'var(--text)', marginBottom: '8px' }}>
              Access Request Pending
            </h1>
            <p style={{ fontSize: '13.5px', color: 'var(--text-2)', lineHeight: '1.5', marginBottom: '24px' }}>
              Your signup request has been submitted to the platform administrator. You will be able to access the dashboard as soon as your account is approved.
            </p>
            <div style={{ display: 'flex', gap: '10px' }}>
              <button
                onClick={fetchStatus}
                disabled={checking}
                style={{
                  flex: 1,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  gap: '6px',
                  padding: '9px 14px',
                  background: 'var(--surface2)',
                  border: '1px solid var(--border)',
                  borderRadius: '6px',
                  fontSize: '13px',
                  fontWeight: 600,
                  color: 'var(--text)',
                  cursor: checking ? 'not-allowed' : 'pointer'
                }}
              >
                <RefreshCw size={14} className={checking ? 'animate-spin' : ''} />
                {checking ? 'Checking...' : 'Check again'}
              </button>
              <button
                onClick={handleSignOut}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '6px',
                  padding: '9px 14px',
                  background: 'transparent',
                  border: '1px solid var(--border)',
                  borderRadius: '6px',
                  fontSize: '13px',
                  color: 'var(--text-2)',
                  cursor: 'pointer'
                }}
              >
                <LogOut size={14} />
                Sign Out
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

export default PendingApproval;
