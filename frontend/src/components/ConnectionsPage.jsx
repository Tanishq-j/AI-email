import React, { useEffect, useState } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import axios from 'axios';
import {
  Mail, Calendar, MessageSquare, CheckSquare,
  AlertTriangle, CheckCircle, XCircle, RefreshCw,
  ExternalLink, Trash2, Send, Info
} from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';

const API_BASE = `${import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'}/api/v1`;

export default function ConnectionsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const { user } = useAuth();

  const [connections, setConnections] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [bannerNotice, setBannerNotice] = useState(null);

  // Modal states
  const [googleExplainerOpen, setGoogleExplainerOpen] = useState(false);
  const [disconnectModalConn, setDisconnectModalConn] = useState(null);
  const [actionLoading, setActionLoading] = useState(false);

  // Slack channel settings
  const [slackChannels, setSlackChannels] = useState([]);
  const [selectedSlackChannel, setSelectedSlackChannel] = useState('');
  const [slackTestStatus, setSlackTestStatus] = useState(null);

  // Jira project settings
  const [jiraProjects, setJiraProjects] = useState([]);
  const [selectedJiraProject, setSelectedJiraProject] = useState('');
  const [selectedJiraIssueType, setSelectedJiraIssueType] = useState('Task');
  const [selectedJiraSite, setSelectedJiraSite] = useState('');

  // Handle URL query parameters after OAuth redirect
  useEffect(() => {
    const connected = searchParams.get('connected');
    const err = searchParams.get('error');

    if (connected) {
      setBannerNotice({
        type: 'success',
        text: `Successfully connected ${connected.toUpperCase()} account.`
      });
      searchParams.delete('connected');
      setSearchParams(searchParams);
    } else if (err) {
      let msg = 'OAuth connection failed.';
      if (err === 'access_denied') msg = 'Access was denied or cancelled.';
      else if (err === 'capacity_reached') msg = 'The Google connection demo is currently at capacity.';
      else if (err === 'no_permissions_granted') msg = 'No capability permissions were granted on the consent screen.';
      else if (err === 'slack_workspace_already_connected') msg = 'This Slack workspace is already connected to another Maileo account.';
      else if (err === 'no_jira_site') msg = 'No accessible Jira site was found on your Atlassian account.';
      else if (err === 'invalid_state') msg = 'OAuth state was invalid or expired. Please try connecting again.';

      setBannerNotice({ type: 'error', text: msg });
      searchParams.delete('error');
      searchParams.delete('platform');
      setSearchParams(searchParams);
    }
  }, [searchParams]);

  const fetchConnections = async () => {
    setLoading(true);
    try {
      const res = await axios.get(`${API_BASE}/connections`);
      setConnections(res.data);
      setError(null);

      // Check Slack settings
      const slackConn = res.data.find(c => c.platform === 'slack' && c.status === 'active');
      if (slackConn) {
        setSelectedSlackChannel(slackConn.settings?.escalation_channel_id || '');
        loadSlackChannels(slackConn.id);
      }

      // Check Jira settings
      const jiraConn = res.data.find(c => c.platform === 'jira');
      if (jiraConn) {
        setSelectedJiraProject(jiraConn.settings?.project_key || '');
        setSelectedJiraIssueType(jiraConn.settings?.issue_type || 'Task');
        setSelectedJiraSite(jiraConn.settings?.cloud_id || '');
        if (jiraConn.settings?.cloud_id) {
          loadJiraProjects(jiraConn.id);
        }
      }
    } catch (e) {
      setError('Failed to load platform connections. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchConnections();
  }, []);

  const loadSlackChannels = async (connId) => {
    try {
      const res = await axios.get(`${API_BASE}/connections/${connId}/slack/channels`);
      setSlackChannels(res.data.channels || []);
    } catch (e) {
      console.warn('Could not load Slack channels:', e);
    }
  };

  const loadJiraProjects = async (connId) => {
    try {
      const res = await axios.get(`${API_BASE}/connections/${connId}/jira/projects`);
      setJiraProjects(res.data.projects || []);
    } catch (e) {
      console.warn('Could not load Jira projects:', e);
    }
  };

  const startAuthorize = async (platform) => {
    if (platform === 'google') {
      setGoogleExplainerOpen(true);
      return;
    }
    proceedWithAuthorize(platform);
  };

  const proceedWithAuthorize = async (platform) => {
    setActionLoading(true);
    try {
      const res = await axios.post(`${API_BASE}/connections/${platform}/authorize`, { scope: 'user' });
      const authUrl = res.data.authorize_url;
      window.location.href = authUrl;
    } catch (e) {
      alert(e.response?.data?.detail || 'Failed to start authorization.');
      setActionLoading(false);
    }
  };

  const handleDisconnect = async () => {
    if (!disconnectModalConn) return;
    setActionLoading(true);
    try {
      await axios.post(`${API_BASE}/connections/${disconnectModalConn.id}/disconnect`);
      setDisconnectModalConn(null);
      await fetchConnections();
    } catch (e) {
      alert('Failed to disconnect. Please try again.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleSaveSlackSettings = async (connId) => {
    if (!selectedSlackChannel) return;
    setActionLoading(true);
    try {
      await axios.put(`${API_BASE}/connections/${connId}/settings`, {
        settings: { escalation_channel_id: selectedSlackChannel }
      });
      setBannerNotice({ type: 'success', text: 'Slack escalation channel saved.' });
      await fetchConnections();
    } catch (e) {
      alert('Failed to save Slack settings.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleSendSlackTest = async (connId) => {
    if (!selectedSlackChannel) {
      alert('Please select and save an escalation channel first.');
      return;
    }
    setSlackTestStatus('Sending test alert to Slack...');
    try {
      await axios.put(`${API_BASE}/connections/${connId}/settings`, {
        settings: { escalation_channel_id: selectedSlackChannel }
      });
      const res = await axios.post(`${API_BASE}/connections/${connId}/test`, {
        channel_id: selectedSlackChannel
      });
      setSlackTestStatus(res.data?.message || 'Test alert delivered successfully to channel!');
    } catch (e) {
      setSlackTestStatus(e?.response?.data?.detail || 'Failed to deliver test message. Check bot channel membership.');
    }
  };

  const handleSaveJiraSettings = async (connId, availableSites) => {
    const payload = {
      project_key: selectedJiraProject,
      issue_type: selectedJiraIssueType
    };
    if (selectedJiraSite) {
      payload.cloud_id = selectedJiraSite;
      const match = availableSites?.find(s => s.id === selectedJiraSite);
      if (match?.url) payload.site_url = match.url;
    }
    setActionLoading(true);
    try {
      await axios.put(`${API_BASE}/connections/${connId}/settings`, { settings: payload });
      setBannerNotice({ type: 'success', text: 'Jira settings saved successfully.' });
      await fetchConnections();
    } catch (e) {
      alert('Failed to save Jira settings.');
    } finally {
      setActionLoading(false);
    }
  };

  // Find individual connection rows
  const googleConn = connections.find(c => c.platform === 'google');
  const slackConn = connections.find(c => c.platform === 'slack');
  const jiraConn = connections.find(c => c.platform === 'jira');

  const hasNeedsReconnect = connections.some(c => c.status === 'needs_reconnect' || c.status === 'error');

  return (
    <div style={{ padding: '24px 28px', maxWidth: '1000px', margin: '0 auto', color: 'var(--text-1)' }}>
      {/* Page Title */}
      <div style={{ marginBottom: '24px' }}>
        <h1 style={{ fontSize: '20px', fontWeight: 600, margin: '0 0 6px 0', letterSpacing: '-0.01em' }}>
          Platform Connections
        </h1>
        <p style={{ margin: 0, fontSize: '13px', color: 'var(--text-3)' }}>
          Connect and manage integrations for email ingestion, calendar scheduling, Slack alerts, and Jira issue tracking.
        </p>
      </div>

      {/* Query param notification banner */}
      {bannerNotice && (
        <div style={{
          display: 'flex', alignItems: 'center', justifyContent: 'space-between',
          padding: '10px 14px', borderRadius: '8px', marginBottom: '16px',
          background: bannerNotice.type === 'success' ? 'rgba(34,197,94,0.1)' : 'rgba(239,68,68,0.1)',
          border: `1px solid ${bannerNotice.type === 'success' ? 'rgba(34,197,94,0.3)' : 'rgba(239,68,68,0.3)'}`,
          color: bannerNotice.type === 'success' ? '#4ade80' : '#f87171',
          fontSize: '13px'
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            {bannerNotice.type === 'success' ? <CheckCircle size={15} /> : <AlertTriangle size={15} />}
            {bannerNotice.text}
          </div>
          <button
            onClick={() => setBannerNotice(null)}
            style={{ background: 'none', border: 'none', color: 'inherit', cursor: 'pointer', fontSize: '13px' }}
          >
            ✕
          </button>
        </div>
      )}

      {/* Global attention banner if any connection needs reconnect */}
      {hasNeedsReconnect && (
        <div style={{
          display: 'flex', alignItems: 'center', gap: '10px',
          padding: '12px 16px', borderRadius: '8px', marginBottom: '20px',
          background: 'rgba(245,158,11,0.1)', border: '1px solid rgba(245,158,11,0.3)',
          color: '#fbbf24', fontSize: '13px'
        }}>
          <AlertTriangle size={16} />
          <div>
            <strong>Attention:</strong> One or more platform connections require re-authentication. Click Reconnect below to resume automations.
          </div>
        </div>
      )}

      {loading ? (
        <div style={{ padding: '32px', textAlign: 'center', color: 'var(--text-3)', fontSize: '13px' }}>
          Loading platform connections…
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>

          {/* ── CARD 1: GOOGLE (GMAIL & CALENDAR) ─────────────────────────── */}
          <div style={{
            background: 'var(--surface)', border: '1px solid var(--border)',
            borderRadius: '10px', padding: '18px 20px'
          }}>
            <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', marginBottom: '14px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
                <div style={{
                  width: '36px', height: '36px', borderRadius: '8px',
                  background: 'rgba(59,130,246,0.1)', display: 'flex', alignItems: 'center', justifyContent: 'center',
                  color: '#3b82f6'
                }}>
                  <Mail size={18} />
                </div>
                <div>
                  <div style={{ fontSize: '14px', fontWeight: 600 }}>Google Workspace</div>
                  <div style={{ fontSize: '12px', color: 'var(--text-3)' }}>Gmail & Google Calendar integrations</div>
                </div>
              </div>

              {/* Status Badge */}
              <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                {googleConn?.status === 'active' ? (
                  <span style={{
                    fontSize: '11px', padding: '3px 8px', borderRadius: '6px',
                    background: 'rgba(34,197,94,0.15)', color: '#4ade80', fontWeight: 500
                  }}>
                    Connected
                  </span>
                ) : googleConn?.status === 'needs_reconnect' ? (
                  <span style={{
                    fontSize: '11px', padding: '3px 8px', borderRadius: '6px',
                    background: 'rgba(245,158,11,0.15)', color: '#fbbf24', fontWeight: 500
                  }}>
                    Needs Reconnect
                  </span>
                ) : googleConn?.status === 'error' ? (
                  <span style={{
                    fontSize: '11px', padding: '3px 8px', borderRadius: '6px',
                    background: 'rgba(239,68,68,0.15)', color: '#f87171', fontWeight: 500
                  }}>
                    Error
                  </span>
                ) : (
                  <span style={{
                    fontSize: '11px', padding: '3px 8px', borderRadius: '6px',
                    background: 'rgba(148,163,184,0.15)', color: 'var(--text-3)', fontWeight: 500
                  }}>
                    Not Connected
                  </span>
                )}
              </div>
            </div>

            {googleConn && googleConn.status !== 'revoked' ? (
              <div>
                <div style={{ fontSize: '12.5px', marginBottom: '10px' }}>
                  <span style={{ color: 'var(--text-3)' }}>Account: </span>
                  <strong>{googleConn.external_account_label || 'Connected Google Account'}</strong>
                </div>

                {/* Capabilities list */}
                <div style={{ display: 'flex', gap: '12px', marginBottom: '14px', fontSize: '12px' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
                    <Mail size={14} color={googleConn.capabilities.includes('gmail') ? '#4ade80' : '#94a3b8'} />
                    <span>Gmail Ingestion & Send: {googleConn.capabilities.includes('gmail') ? 'Enabled' : 'Disabled (Unticked)'}</span>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
                    <Calendar size={14} color={googleConn.capabilities.includes('calendar') ? '#4ade80' : '#94a3b8'} />
                    <span>Calendar Scheduling: {googleConn.capabilities.includes('calendar') ? 'Enabled' : 'Disabled'}</span>
                  </div>
                </div>

                {/* Sync info */}
                {googleConn.sync_state && (
                  <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginBottom: '14px' }}>
                    Last successful sync: {googleConn.sync_state.last_success_at ? new Date(googleConn.sync_state.last_success_at).toLocaleTimeString() : 'Pending'}
                  </div>
                )}

                {/* Buttons */}
                <div style={{ display: 'flex', gap: '8px' }}>
                  {googleConn.status !== 'active' ? (
                    <button
                      onClick={() => startAuthorize('google')}
                      style={{
                        padding: '6px 12px', borderRadius: '8px', border: 'none',
                        background: 'var(--primary)', color: '#fff', fontSize: '12px', fontWeight: 500, cursor: 'pointer'
                      }}
                    >
                      Reconnect Google
                    </button>
                  ) : null}

                  <button
                    onClick={() => setDisconnectModalConn(googleConn)}
                    style={{
                      padding: '6px 12px', borderRadius: '8px',
                      border: '1px solid var(--border)', background: 'transparent',
                      color: 'var(--text-2)', fontSize: '12px', cursor: 'pointer',
                      display: 'flex', alignItems: 'center', gap: '6px'
                    }}
                  >
                    <Trash2 size={13} />
                    Disconnect
                  </button>
                </div>
              </div>
            ) : (
              <div>
                <p style={{ fontSize: '12.5px', color: 'var(--text-3)', margin: '0 0 14px 0' }}>
                  Connect your Google account to read incoming emails, generate draft replies, and schedule meetings.
                </p>
                <button
                  onClick={() => startAuthorize('google')}
                  style={{
                    padding: '7px 14px', borderRadius: '8px', border: 'none',
                    background: 'var(--primary)', color: '#fff', fontSize: '12.5px', fontWeight: 500, cursor: 'pointer'
                  }}
                >
                  Connect Google
                </button>
              </div>
            )}
          </div>

          {/* ── CARD 2: SLACK ────────────────────────────────────────────── */}
          <div style={{
            background: 'var(--surface)', border: '1px solid var(--border)',
            borderRadius: '10px', padding: '18px 20px'
          }}>
            <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', marginBottom: '14px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
                <div style={{
                  width: '36px', height: '36px', borderRadius: '8px',
                  background: 'rgba(234,179,8,0.1)', display: 'flex', alignItems: 'center', justifyContent: 'center',
                  color: '#eab308'
                }}>
                  <MessageSquare size={18} />
                </div>
                <div>
                  <div style={{ fontSize: '14px', fontWeight: 600 }}>Slack</div>
                  <div style={{ fontSize: '12px', color: 'var(--text-3)' }}>Workspace channel notifications & urgent alerts</div>
                </div>
              </div>

              {/* Status Badge */}
              <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                {slackConn?.status === 'active' ? (
                  <span style={{
                    fontSize: '11px', padding: '3px 8px', borderRadius: '6px',
                    background: 'rgba(34,197,94,0.15)', color: '#4ade80', fontWeight: 500
                  }}>
                    Connected
                  </span>
                ) : (
                  <span style={{
                    fontSize: '11px', padding: '3px 8px', borderRadius: '6px',
                    background: 'rgba(148,163,184,0.15)', color: 'var(--text-3)', fontWeight: 500
                  }}>
                    Not Connected
                  </span>
                )}
              </div>
            </div>

            {slackConn && slackConn.status === 'active' ? (
              <div>
                <div style={{ fontSize: '12.5px', marginBottom: '12px' }}>
                  <span style={{ color: 'var(--text-3)' }}>Workspace: </span>
                  <strong>{slackConn.external_account_label || 'Connected Workspace'}</strong>
                </div>

                {/* Escalation channel picker */}
                <div style={{ marginBottom: '12px' }}>
                  <label style={{ display: 'block', fontSize: '12px', fontWeight: 500, marginBottom: '6px' }}>
                    Escalation Alert Channel
                  </label>
                  <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
                    <select
                      value={selectedSlackChannel}
                      onChange={e => setSelectedSlackChannel(e.target.value)}
                      style={{
                        padding: '6px 10px', borderRadius: '8px',
                        border: '1px solid var(--border)', background: 'var(--bg)',
                        color: 'var(--text-1)', fontSize: '12px', minWidth: '220px'
                      }}
                    >
                      <option value="">Select a channel…</option>
                      {slackChannels.map(c => (
                        <option key={c.id} value={c.id}>
                          #{c.name} {c.is_private ? '(private)' : ''}
                        </option>
                      ))}
                    </select>
                    <button
                      onClick={() => handleSaveSlackSettings(slackConn.id)}
                      disabled={actionLoading}
                      style={{
                        padding: '6px 12px', borderRadius: '8px', border: '1px solid var(--border)',
                        background: 'var(--surface-hover)', color: 'var(--text-1)', fontSize: '12px', cursor: 'pointer'
                      }}
                    >
                      Save Channel
                    </button>
                    <button
                      onClick={() => handleSendSlackTest(slackConn.id)}
                      style={{
                        padding: '6px 12px', borderRadius: '8px', border: 'none',
                        background: 'var(--primary)', color: '#fff', fontSize: '12px', cursor: 'pointer',
                        display: 'flex', alignItems: 'center', gap: '5px'
                      }}
                    >
                      <Send size={12} />
                      Test Alert
                    </button>
                  </div>
                  {slackTestStatus && (
                    <div style={{ fontSize: '11.5px', marginTop: '6px', color: slackTestStatus.includes('success') ? '#4ade80' : '#fbbf24' }}>
                      {slackTestStatus}
                    </div>
                  )}
                  <div style={{ fontSize: '11px', color: 'var(--text-3)', marginTop: '6px' }}>
                    Note: For private channels, please invite the bot first: <code style={{ background: 'var(--bg)', padding: '2px 4px', borderRadius: '4px' }}>/invite @Maileo</code>
                  </div>
                </div>

                <div style={{ display: 'flex', gap: '8px', marginTop: '16px' }}>
                  <button
                    onClick={() => setDisconnectModalConn(slackConn)}
                    style={{
                      padding: '6px 12px', borderRadius: '8px',
                      border: '1px solid var(--border)', background: 'transparent',
                      color: 'var(--text-2)', fontSize: '12px', cursor: 'pointer',
                      display: 'flex', alignItems: 'center', gap: '6px'
                    }}
                  >
                    <Trash2 size={13} />
                    Disconnect
                  </button>
                </div>
              </div>
            ) : (
              <div>
                <p style={{ fontSize: '12.5px', color: 'var(--text-3)', margin: '0 0 14px 0' }}>
                  Connect a Slack workspace to post critical and high-urgency email alerts directly into a designated team channel.
                </p>
                <button
                  onClick={() => startAuthorize('slack')}
                  style={{
                    padding: '7px 14px', borderRadius: '8px', border: 'none',
                    background: 'var(--primary)', color: '#fff', fontSize: '12.5px', fontWeight: 500, cursor: 'pointer'
                  }}
                >
                  Connect Slack
                </button>
              </div>
            )}
          </div>

          {/* ── CARD 3: JIRA ─────────────────────────────────────────────── */}
          <div style={{
            background: 'var(--surface)', border: '1px solid var(--border)',
            borderRadius: '10px', padding: '18px 20px'
          }}>
            <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', marginBottom: '14px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
                <div style={{
                  width: '36px', height: '36px', borderRadius: '8px',
                  background: 'rgba(99,102,241,0.1)', display: 'flex', alignItems: 'center', justifyContent: 'center',
                  color: '#6366f1'
                }}>
                  <CheckSquare size={18} />
                </div>
                <div>
                  <div style={{ fontSize: '14px', fontWeight: 600 }}>Atlassian Jira</div>
                  <div style={{ fontSize: '12px', color: 'var(--text-3)' }}>Automated issue creation for high-urgency requests</div>
                </div>
              </div>

              {/* Status Badge */}
              <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                {jiraConn?.status === 'active' ? (
                  <span style={{
                    fontSize: '11px', padding: '3px 8px', borderRadius: '6px',
                    background: 'rgba(34,197,94,0.15)', color: '#4ade80', fontWeight: 500
                  }}>
                    Connected
                  </span>
                ) : jiraConn?.status === 'pending' ? (
                  <span style={{
                    fontSize: '11px', padding: '3px 8px', borderRadius: '6px',
                    background: 'rgba(245,158,11,0.15)', color: '#fbbf24', fontWeight: 500
                  }}>
                    Site Selection Pending
                  </span>
                ) : (
                  <span style={{
                    fontSize: '11px', padding: '3px 8px', borderRadius: '6px',
                    background: 'rgba(148,163,184,0.15)', color: 'var(--text-3)', fontWeight: 500
                  }}>
                    Not Connected
                  </span>
                )}
              </div>
            </div>

            {jiraConn && jiraConn.status !== 'revoked' ? (
              <div>
                <div style={{ fontSize: '12.5px', marginBottom: '12px' }}>
                  <span style={{ color: 'var(--text-3)' }}>Connected Site: </span>
                  <strong>{jiraConn.external_account_label || jiraConn.settings?.site_url || 'Jira Cloud'}</strong>
                </div>

                {/* Multiple sites selector if pending */}
                {jiraConn.settings?.available_sites && jiraConn.settings.available_sites.length > 1 && (
                  <div style={{ marginBottom: '12px' }}>
                    <label style={{ display: 'block', fontSize: '12px', fontWeight: 500, marginBottom: '6px' }}>
                      Select Jira Cloud Site
                    </label>
                    <select
                      value={selectedJiraSite}
                      onChange={e => setSelectedJiraSite(e.target.value)}
                      style={{
                        padding: '6px 10px', borderRadius: '8px',
                        border: '1px solid var(--border)', background: 'var(--bg)',
                        color: 'var(--text-1)', fontSize: '12px', minWidth: '240px'
                      }}
                    >
                      <option value="">Select site…</option>
                      {jiraConn.settings.available_sites.map(s => (
                        <option key={s.id} value={s.id}>{s.name || s.url}</option>
                      ))}
                    </select>
                  </div>
                )}

                {/* Project selector */}
                <div style={{ display: 'flex', gap: '12px', marginBottom: '14px', flexWrap: 'wrap' }}>
                  <div>
                    <label style={{ display: 'block', fontSize: '12px', fontWeight: 500, marginBottom: '6px' }}>
                      Target Project
                    </label>
                    <select
                      value={selectedJiraProject}
                      onChange={e => setSelectedJiraProject(e.target.value)}
                      style={{
                        padding: '6px 10px', borderRadius: '8px',
                        border: '1px solid var(--border)', background: 'var(--bg)',
                        color: 'var(--text-1)', fontSize: '12px', minWidth: '180px'
                      }}
                    >
                      <option value="">Select project…</option>
                      {jiraProjects.map(p => (
                        <option key={p.id} value={p.key}>{p.key} - {p.name}</option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label style={{ display: 'block', fontSize: '12px', fontWeight: 500, marginBottom: '6px' }}>
                      Issue Type
                    </label>
                    <select
                      value={selectedJiraIssueType}
                      onChange={e => setSelectedJiraIssueType(e.target.value)}
                      style={{
                        padding: '6px 10px', borderRadius: '8px',
                        border: '1px solid var(--border)', background: 'var(--bg)',
                        color: 'var(--text-1)', fontSize: '12px', minWidth: '120px'
                      }}
                    >
                      <option value="Task">Task</option>
                      <option value="Bug">Bug</option>
                      <option value="Story">Story</option>
                    </select>
                  </div>

                  <div style={{ display: 'flex', alignItems: 'flex-end' }}>
                    <button
                      onClick={() => handleSaveJiraSettings(jiraConn.id, jiraConn.settings?.available_sites)}
                      disabled={actionLoading}
                      style={{
                        padding: '6px 14px', borderRadius: '8px', border: '1px solid var(--border)',
                        background: 'var(--surface-hover)', color: 'var(--text-1)', fontSize: '12px', cursor: 'pointer'
                      }}
                    >
                      Save Jira Settings
                    </button>
                  </div>
                </div>

                <div style={{ display: 'flex', gap: '8px' }}>
                  <button
                    onClick={() => setDisconnectModalConn(jiraConn)}
                    style={{
                      padding: '6px 12px', borderRadius: '8px',
                      border: '1px solid var(--border)', background: 'transparent',
                      color: 'var(--text-2)', fontSize: '12px', cursor: 'pointer',
                      display: 'flex', alignItems: 'center', gap: '6px'
                    }}
                  >
                    <Trash2 size={13} />
                    Disconnect
                  </button>
                </div>
              </div>
            ) : (
              <div>
                <p style={{ fontSize: '12.5px', color: 'var(--text-3)', margin: '0 0 14px 0' }}>
                  Connect your Jira account to automatically create tracked issues when high-urgency action items are detected.
                </p>
                <button
                  onClick={() => startAuthorize('jira')}
                  style={{
                    padding: '7px 14px', borderRadius: '8px', border: 'none',
                    background: 'var(--primary)', color: '#fff', fontSize: '12.5px', fontWeight: 500, cursor: 'pointer'
                  }}
                >
                  Connect Jira
                </button>
              </div>
            )}
          </div>

        </div>
      )}

      {/* ── MODAL: GOOGLE UNVERIFIED APP EXPLAINER ────────────────────────── */}
      {googleExplainerOpen && (
        <div style={{
          position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.6)',
          display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000
        }}>
          <div style={{
            background: 'var(--surface)', border: '1px solid var(--border)',
            borderRadius: '10px', width: '460px', padding: '24px', maxWidth: '90%'
          }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '14px' }}>
              <Info size={20} color="var(--primary)" />
              <h2 style={{ fontSize: '16px', fontWeight: 600, margin: 0 }}>
                Google Notice: Verification in Progress
              </h2>
            </div>
            <p style={{ fontSize: '13px', lineHeight: 1.5, color: 'var(--text-2)', margin: '0 0 16px 0' }}>
              Because Maileo is a demonstration prototype currently undergoing Google OAuth review, Google will display an <strong>"unverified app"</strong> screen when you sign in.
            </p>
            <div style={{
              background: 'var(--bg)', padding: '12px 14px', borderRadius: '8px',
              fontSize: '12.5px', color: 'var(--text-2)', marginBottom: '20px', lineHeight: 1.4
            }}>
              To proceed on Google's consent screen:
              <ol style={{ margin: '6px 0 0 0', paddingLeft: '18px' }}>
                <li>Click <strong>Advanced</strong> at the bottom of the warning</li>
                <li>Click <strong>Go to Maileo (unsafe)</strong> to proceed</li>
                <li>Ensure all checkboxes for Gmail and Calendar are ticked</li>
              </ol>
            </div>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px' }}>
              <button
                onClick={() => setGoogleExplainerOpen(false)}
                style={{
                  padding: '7px 14px', borderRadius: '8px', border: '1px solid var(--border)',
                  background: 'transparent', color: 'var(--text-2)', fontSize: '12.5px', cursor: 'pointer'
                }}
              >
                Cancel
              </button>
              <button
                onClick={() => {
                  setGoogleExplainerOpen(false);
                  proceedWithAuthorize('google');
                }}
                style={{
                  padding: '7px 16px', borderRadius: '8px', border: 'none',
                  background: 'var(--primary)', color: '#fff', fontSize: '12.5px', fontWeight: 500, cursor: 'pointer'
                }}
              >
                Continue to Google
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ── MODAL: CONFIRM DISCONNECT ─────────────────────────────────────── */}
      {disconnectModalConn && (
        <div style={{
          position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.6)',
          display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000
        }}>
          <div style={{
            background: 'var(--surface)', border: '1px solid var(--border)',
            borderRadius: '10px', width: '420px', padding: '24px', maxWidth: '90%'
          }}>
            <h2 style={{ fontSize: '16px', fontWeight: 600, margin: '0 0 10px 0' }}>
              Disconnect {disconnectModalConn.platform.toUpperCase()}?
            </h2>
            <p style={{ fontSize: '13px', lineHeight: 1.5, color: 'var(--text-2)', margin: '0 0 20px 0' }}>
              Are you sure you want to disconnect this platform? Encrypted credentials and active automation executors will be revoked immediately.
            </p>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px' }}>
              <button
                onClick={() => setDisconnectModalConn(null)}
                style={{
                  padding: '7px 14px', borderRadius: '8px', border: '1px solid var(--border)',
                  background: 'transparent', color: 'var(--text-2)', fontSize: '12.5px', cursor: 'pointer'
                }}
              >
                Cancel
              </button>
              <button
                onClick={handleDisconnect}
                disabled={actionLoading}
                style={{
                  padding: '7px 16px', borderRadius: '8px', border: 'none',
                  background: '#ef4444', color: '#fff', fontSize: '12.5px', fontWeight: 500, cursor: 'pointer'
                }}
              >
                {actionLoading ? 'Disconnecting…' : 'Disconnect'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
