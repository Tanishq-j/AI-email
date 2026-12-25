import React, { useEffect, useState } from 'react';
import axios from 'axios';

const API_BASE = import.meta.env.VITE_API_BASE_URL || import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000';

export default function DemoSandbox() {
  const [sessionId, setSessionId] = useState(() => sessionStorage.getItem('maileo_demo_session') || '');
  const [expiresAt, setExpiresAt] = useState('');
  const [items, setItems] = useState([]);
  const [sender, setSender] = useState('visitor@example.com');
  const [subject, setSubject] = useState('Demo inquiry');
  const [body, setBody] = useState('Can we schedule a 15-minute product walkthrough tomorrow?');
  const [outTarget, setOutTarget] = useState('stranger@example.com');
  const [outBody, setOutBody] = useState('Thanks for reaching out — here is a calendar link.');
  const [requireApproval, setRequireApproval] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const createSession = async () => {
    setError('');
    const res = await axios.post(`${API_BASE}/demo/session`);
    sessionStorage.setItem('maileo_demo_session', res.data.session_token);
    setSessionId(res.data.session_token);
    setExpiresAt(res.data.expires_at);
    setItems([]);
  };

  const fetchItems = async (sid) => {
    if (!sid) return;
    try {
      const res = await axios.get(`${API_BASE}/demo/${sid}/activity`);
      const data = res.data;
      setItems([
        ...(data.inbound || []).map((x) => ({ ...x, kind: 'inbound', status: x.status })),
        ...(data.drafts || []).map((x) => ({ ...x, kind: 'draft', status: x.status })),
        ...(data.actions || []).map((x) => ({ ...x, kind: 'action', status: x.status })),
      ]);
    } catch {
      setItems([]);
    }
  };

  useEffect(() => {
    if (!sessionId) {
      createSession().catch(() => setError('Could not start demo session.'));
    } else {
      fetchItems(sessionId);
    }
  }, [sessionId]);

  const submitInbound = async (e) => {
    e.preventDefault();
    if (!sessionId) return;
    setBusy(true);
    setError('');
    try {
      await axios.post(
        `${API_BASE}/demo/${sessionId}/simulate-inbound`,
        { channel: 'email', sender, subject, body }
      );
      await fetchItems(sessionId);
    } catch (err) {
      setError(err.response?.data?.detail || 'Inbound simulation failed.');
    } finally {
      setBusy(false);
    }
  };

  const submitOutbound = async (e) => {
    e.preventDefault();
    if (!sessionId) return;
    setBusy(true);
    setError('');
    try {
      await axios.post(
        `${API_BASE}/demo/${sessionId}/outbound`,
        { action: 'send_email', target: outTarget, subject, body: outBody, require_approval: requireApproval }
      );
      await fetchItems(sessionId);
    } catch (err) {
      setError(err.response?.data?.detail || 'Outbound test failed.');
    } finally {
      setBusy(false);
    }
  };

  const inputStyle = {
    width: '100%',
    padding: '8px 10px',
    borderRadius: '8px',
    border: '1px solid var(--border)',
    background: 'var(--surface)',
    color: 'var(--text)',
    fontSize: '14px',
  };

  const cardStyle = {
    background: 'var(--surface)',
    border: '1px solid var(--border)',
    borderRadius: '8px',
    padding: '20px',
  };

  return (
    <div style={{ minHeight: '100vh', background: 'var(--bg)', color: 'var(--text)', padding: '24px' }}>
      <div style={{ maxWidth: '1120px', margin: '0 auto', display: 'flex', flexDirection: 'column', gap: '20px' }}>
        <div style={{ ...cardStyle, display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
          <div>
            <h1 style={{ fontSize: '20px', fontWeight: 700, margin: 0 }}>Maileo Demo Sandbox</h1>
            <div style={{ fontSize: '13px', color: 'var(--text-2)', marginTop: '4px' }}>
              Session: <code>{sessionId ? sessionId.slice(0, 12) + '...' : 'initializing'}</code>
              {expiresAt ? ` · Expires ${new Date(expiresAt).toLocaleTimeString()}` : ''}
            </div>
          </div>
          <button
            type="button"
            onClick={createSession}
            style={{
              padding: '8px 14px',
              borderRadius: '8px',
              border: '1px solid var(--border)',
              background: 'var(--surface2)',
              color: 'var(--text)',
              fontSize: '13px',
              fontWeight: 600,
              cursor: 'pointer',
            }}
          >
            New Session
          </button>
        </div>

        {error && (
          <div style={{ ...cardStyle, borderColor: '#dc2626', color: '#dc2626', fontSize: '13px' }}>
            {error}
          </div>
        )}

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '20px' }}>
          <form onSubmit={submitInbound} style={{ ...cardStyle, display: 'flex', flexDirection: 'column', gap: '12px' }}>
            <h2 style={{ fontSize: '16px', fontWeight: 700, margin: 0 }}>Simulate Inbound Email</h2>
            <label style={{ fontSize: '13px', color: 'var(--text-2)' }}>
              From
              <input style={{ ...inputStyle, marginTop: '4px' }} value={sender} onChange={(e) => setSender(e.target.value)} required />
            </label>
            <label style={{ fontSize: '13px', color: 'var(--text-2)' }}>
              Subject
              <input style={{ ...inputStyle, marginTop: '4px' }} value={subject} onChange={(e) => setSubject(e.target.value)} />
            </label>
            <label style={{ fontSize: '13px', color: 'var(--text-2)' }}>
              Message
              <textarea rows={3} style={{ ...inputStyle, marginTop: '4px' }} value={body} onChange={(e) => setBody(e.target.value)} required />
            </label>
            <button
              type="submit"
              disabled={busy}
              style={{
                padding: '9px 14px',
                borderRadius: '8px',
                border: 'none',
                background: 'var(--primary)',
                color: '#ffffff',
                fontSize: '14px',
                fontWeight: 600,
                cursor: 'pointer',
              }}
            >
              {busy ? 'Running...' : 'Run Pipeline & Draft'}
            </button>
          </form>

          <form onSubmit={submitOutbound} style={{ ...cardStyle, display: 'flex', flexDirection: 'column', gap: '12px' }}>
            <h2 style={{ fontSize: '16px', fontWeight: 700, margin: 0 }}>Test Outbound Safety</h2>
            <label style={{ fontSize: '13px', color: 'var(--text-2)' }}>
              Target Recipient
              <input style={{ ...inputStyle, marginTop: '4px' }} value={outTarget} onChange={(e) => setOutTarget(e.target.value)} required />
            </label>
            <label style={{ fontSize: '13px', color: 'var(--text-2)' }}>
              Body
              <textarea rows={3} style={{ ...inputStyle, marginTop: '4px' }} value={outBody} onChange={(e) => setOutBody(e.target.value)} required />
            </label>
            <label style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '13px', color: 'var(--text-2)' }}>
              <input type="checkbox" checked={requireApproval} onChange={(e) => setRequireApproval(e.target.checked)} />
              Hold in operator approval queue (backstop)
            </label>
            <button
              type="submit"
              disabled={busy}
              style={{
                padding: '9px 14px',
                borderRadius: '8px',
                border: '1px solid var(--border)',
                background: 'var(--surface2)',
                color: 'var(--text)',
                fontSize: '14px',
                fontWeight: 600,
                cursor: 'pointer',
              }}
            >
              Send Outbound
            </button>
          </form>
        </div>

        <div style={cardStyle}>
          <h2 style={{ fontSize: '16px', fontWeight: 700, margin: '0 0 12px 0' }}>Session Activity ({items.length})</h2>
          {items.length === 0 ? (
            <div style={{ fontSize: '13px', color: 'var(--text-2)' }}>No activity in this session yet.</div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
              {items.map((item) => (
                <div
                  key={item.id}
                  style={{
                    padding: '12px',
                    borderRadius: '8px',
                    border: '1px solid var(--border)',
                    background: 'var(--surface2)',
                    fontSize: '13px',
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontWeight: 600 }}>
                    <span>{item.kind}</span>
                    <span style={{ color: 'var(--primary)' }}>{item.status}</span>
                  </div>
                  <div style={{ marginTop: '6px', color: 'var(--text-2)', whiteSpace: 'pre-wrap' }}>
                    {item.payload?.draft || item.payload?.body || JSON.stringify(item.payload)}
                  </div>
                  {item.payload?.effective_target && (
                    <div style={{ marginTop: '4px', fontSize: '12px', color: 'var(--text-2)' }}>
                      Requested: {item.payload.requested_target} → Effective: {item.payload.effective_target}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
