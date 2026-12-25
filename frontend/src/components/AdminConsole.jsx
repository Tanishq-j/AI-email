import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import axios from 'axios';
import { useAuth } from '../contexts/AuthContext';
import {
  Users, UserCheck, Shield, Check, X, Search,
  Copy, AlertTriangle, ArrowLeft, RefreshCw, Slash, Lock, Activity, RotateCcw, BrainCircuit, Database, FileText, Server
} from 'lucide-react';
import toast from 'react-hot-toast';

export default function AdminConsole() {
  const navigate = useNavigate();
  const { user, apiBase, logout } = useAuth();

  const [activeTab, setActiveTab] = useState('requests'); // 'requests' | 'users' | 'queue'
  const [publishingMode, setPublishingMode] = useState('testing');

  // Queue state (Spec 03 §9)
  const [queueData, setQueueData] = useState(null);
  const [loadingQueue, setLoadingQueue] = useState(false);
  const [actionInProgress, setActionInProgress] = useState({});

  // LLM Reliability state (Spec 03b §8)
  const [llmUsage, setLlmUsage] = useState(null);
  const [loadingLlmUsage, setLoadingLlmUsage] = useState(false);
  const [usageDays, setUsageDays] = useState(7);

  // Context Store state (Spec 04 §8)
  const [contextStats, setContextStats] = useState(null);
  const [loadingContextStats, setLoadingContextStats] = useState(false);

  // Audit log state (Spec 05 §3.4)
  const [auditLogs, setAuditLogs] = useState([]);
  const [loadingAudit, setLoadingAudit] = useState(false);
  const [auditActionFilter, setAuditActionFilter] = useState('');
  const [auditOutcomeFilter, setAuditOutcomeFilter] = useState('');

  // System Monitor state (Spec 06 §11)
  const [systemOverview, setSystemOverview] = useState(null);
  const [loadingSystem, setLoadingSystem] = useState(false);

  // Requests state
  const [requests, setRequests] = useState([]);
  const [loadingRequests, setLoadingRequests] = useState(false);
  const [selectedRequest, setSelectedRequest] = useState(null); // for approve modal
  const [rejectingRequest, setRejectingRequest] = useState(null); // for reject modal

  // Users state
  const [usersList, setUsersList] = useState([]);
  const [loadingUsers, setLoadingUsers] = useState(false);
  const [searchTerm, setSearchTerm] = useState('');
  const [suspendingUser, setSuspendingUser] = useState(null); // for suspend modal

  // Form states for Approve modal
  const [orgMode, setOrgMode] = useState('new'); // 'new' | 'existing'
  const [orgName, setOrgName] = useState('');
  const [orgId, setOrgId] = useState('');
  const [userRole, setUserRole] = useState('owner');
  const [allowlistConfirmed, setAllowlistConfirmed] = useState(false);
  const [approveNote, setApproveNote] = useState('');
  const [submittingApprove, setSubmittingApprove] = useState(false);

  // Form states for Reject modal
  const [rejectNote, setRejectNote] = useState('');
  const [submittingReject, setSubmittingReject] = useState(false);

  // Form state for Suspend modal
  const [suspendReason, setSuspendReason] = useState('');
  const [submittingSuspend, setSubmittingSuspend] = useState(false);

  // Fetch public config (publishing mode)
  useEffect(() => {
    const fetchConfig = async () => {
      try {
        const res = await axios.get(`${apiBase}/api/v1/config/public`);
        if (res.data?.google_publishing_mode) {
          setPublishingMode(res.data.google_publishing_mode.trim().toLowerCase());
        }
      } catch (e) {
        console.error('Failed to load public config:', e);
      }
    };
    fetchConfig();
  }, [apiBase]);

  // Load requests
  const loadRequests = async () => {
    setLoadingRequests(true);
    try {
      const res = await axios.get(`${apiBase}/api/v1/admin/signup-requests?status=pending`);
      setRequests(res.data?.requests || []);
    } catch (e) {
      toast.error('Failed to load signup requests');
    } finally {
      setLoadingRequests(false);
    }
  };

  // Load users
  const loadUsers = async (search = '') => {
    setLoadingUsers(true);
    try {
      const url = search.trim()
        ? `${apiBase}/api/v1/admin/users?search=${encodeURIComponent(search.trim())}`
        : `${apiBase}/api/v1/admin/users`;
      const res = await axios.get(url);
      setUsersList(res.data?.users || []);
    } catch (e) {
      toast.error('Failed to load users');
    } finally {
      setLoadingUsers(false);
    }
  };

  // Load Queue Metrics (Spec 03 §9)
  const loadQueue = async () => {
    setLoadingQueue(true);
    try {
      const res = await axios.get(`${apiBase}/api/v1/admin/queue`, { withCredentials: true });
      setQueueData(res.data);
    } catch (err) {
      toast.error('Failed to load queue status');
    } finally {
      setLoadingQueue(false);
    }
  };

  const handleResolveFailure = async (failureId) => {
    setActionInProgress(prev => ({ ...prev, [failureId]: true }));
    try {
      await axios.post(`${apiBase}/api/v1/admin/task-failures/${failureId}/resolve`, {}, { withCredentials: true });
      toast.success('Task failure resolved');
      loadQueue();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to resolve failure');
    } finally {
      setActionInProgress(prev => ({ ...prev, [failureId]: false }));
    }
  };

  const handleRequeueFailure = async (failureId) => {
    setActionInProgress(prev => ({ ...prev, [failureId]: true }));
    try {
      const res = await axios.post(`${apiBase}/api/v1/admin/task-failures/${failureId}/requeue`, {}, { withCredentials: true });
      toast.success(`Task ${res.data?.task_name} requeued`);
      loadQueue();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to requeue task');
    } finally {
      setActionInProgress(prev => ({ ...prev, [failureId]: false }));
    }
  };

  // Load LLM Usage (Spec 03b §8)
  const loadLlmUsage = async (days = usageDays) => {
    setLoadingLlmUsage(true);
    try {
      const res = await axios.get(`${apiBase}/api/v1/admin/llm-usage?days=${days}`, { withCredentials: true });
      setLlmUsage(res.data);
    } catch (e) {
      toast.error('Failed to load LLM usage metrics');
    } finally {
      setLoadingLlmUsage(false);
    }
  };

  // Load Context Stats (Spec 04 §8)
  const loadContextStats = async () => {
    setLoadingContextStats(true);
    try {
      const res = await axios.get(`${apiBase}/api/v1/admin/context`, { withCredentials: true });
      setContextStats(res.data);
    } catch (e) {
      toast.error('Failed to load context stats');
    } finally {
      setLoadingContextStats(false);
    }
  };

  // Load Audit Logs (Spec 05 §3.4)
  const loadAuditLogs = async () => {
    setLoadingAudit(true);
    try {
      let url = `${apiBase}/api/v1/admin/audit?limit=100`;
      if (auditActionFilter) url += `&action=${encodeURIComponent(auditActionFilter)}`;
      if (auditOutcomeFilter) url += `&outcome=${encodeURIComponent(auditOutcomeFilter)}`;
      const res = await axios.get(url, { withCredentials: true });
      setAuditLogs(res.data?.events || []);
    } catch (e) {
      toast.error('Failed to load audit logs');
    } finally {
      setLoadingAudit(false);
    }
  };

  // Load System Overview (Spec 06 §11)
  const loadSystemOverview = async () => {
    setLoadingSystem(true);
    try {
      const res = await axios.get(`${apiBase}/api/v1/admin/system`, { withCredentials: true });
      setSystemOverview(res.data);
    } catch (e) {
      toast.error('Failed to load system overview');
    } finally {
      setLoadingSystem(false);
    }
  };

  useEffect(() => {
    if (activeTab === 'requests') {
      loadRequests();
    } else if (activeTab === 'users') {
      loadUsers(searchTerm);
    } else if (activeTab === 'queue') {
      loadQueue();
    } else if (activeTab === 'ai') {
      loadLlmUsage(usageDays);
    } else if (activeTab === 'context') {
      loadContextStats();
    } else if (activeTab === 'audit') {
      loadAuditLogs();
    } else if (activeTab === 'system') {
      loadSystemOverview();
    }
  }, [activeTab]);

  // Handle Search
  const handleSearchSubmit = (e) => {
    e.preventDefault();
    loadUsers(searchTerm);
  };

  // Open Approve Modal
  const openApproveModal = (req) => {
    setSelectedRequest(req);
    setOrgMode('new');
    setOrgName(`${req.full_name || req.email.split('@')[0]}'s workspace`);
    setOrgId('');
    setUserRole('owner');
    setAllowlistConfirmed(false);
    setApproveNote('');
  };

  // Submit Approval
  const handleApproveSubmit = async (e) => {
    e.preventDefault();
    if (!selectedRequest) return;

    if (publishingMode === 'testing' && !allowlistConfirmed) {
      toast.error('You must confirm adding the email to the Google test users list.');
      return;
    }

    setSubmittingApprove(true);
    try {
      await axios.post(`${apiBase}/api/v1/admin/signup-requests/${selectedRequest.id}/approve`, {
        organization_mode: orgMode,
        organization_name: orgMode === 'new' ? orgName : null,
        organization_id: orgMode === 'existing' ? orgId : null,
        role: userRole,
        google_allowlist_confirmed: allowlistConfirmed,
        note: approveNote.trim() || null
      });

      toast.success(`Approved ${selectedRequest.email}`);
      setSelectedRequest(null);
      loadRequests();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Approval failed');
    } finally {
      setSubmittingApprove(false);
    }
  };

  // Open Reject Modal
  const openRejectModal = (req) => {
    setRejectingRequest(req);
    setRejectNote('');
  };

  // Submit Rejection
  const handleRejectSubmit = async (e) => {
    e.preventDefault();
    if (!rejectingRequest) return;

    setSubmittingReject(true);
    try {
      await axios.post(`${apiBase}/api/v1/admin/signup-requests/${rejectingRequest.id}/reject`, {
        note: rejectNote.trim() || null
      });

      toast.success(`Rejected ${rejectingRequest.email}`);
      setRejectingRequest(null);
      loadRequests();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Rejection failed');
    } finally {
      setSubmittingReject(false);
    }
  };

  // Open Suspend Modal
  const openSuspendModal = (u) => {
    setSuspendingUser(u);
    setSuspendReason('');
  };

  // Submit Suspend
  const handleSuspendSubmit = async (e) => {
    e.preventDefault();
    if (!suspendingUser) return;

    setSubmittingSuspend(true);
    try {
      await axios.post(`${apiBase}/api/v1/admin/users/${suspendingUser.id}/suspend`, {
        reason: suspendReason.trim() || null
      });

      toast.success(`Suspended ${suspendingUser.email}`);
      setSuspendingUser(null);
      loadUsers(searchTerm);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Suspension failed');
    } finally {
      setSubmittingSuspend(false);
    }
  };

  // Handle Unsuspend
  const handleUnsuspend = async (targetUser) => {
    try {
      await axios.post(`${apiBase}/api/v1/admin/users/${targetUser.id}/unsuspend`);
      toast.success(`Reactivated ${targetUser.email}`);
      loadUsers(searchTerm);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Unsuspend failed');
    }
  };

  // Copy email to clipboard helper
  const copyEmail = (text) => {
    navigator.clipboard.writeText(text);
    toast.success('Email copied to clipboard');
  };

  return (
    <div style={{ minHeight: '100vh', background: 'var(--bg)', color: 'var(--text)' }}>
      {/* Top Bar */}
      <header style={{
        background: 'var(--surface)',
        borderBottom: '1px solid var(--border)',
        padding: '14px 24px',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between'
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '16px' }}>
          <button
            onClick={() => navigate('/dashboard/inbox')}
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '6px',
              background: 'transparent',
              border: 'none',
              color: 'var(--text-2)',
              fontSize: '13px',
              fontWeight: 500,
              cursor: 'pointer'
            }}
          >
            <ArrowLeft size={16} />
            Back to Workspace
          </button>
          <div style={{ height: '16px', width: '1px', background: 'var(--border)' }} />
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Shield size={18} style={{ color: 'var(--primary)' }} />
            <span style={{ fontWeight: 700, fontSize: '15px' }}>Platform Administration</span>
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
          <span style={{
            fontSize: '11.5px',
            background: 'var(--surface2)',
            padding: '4px 10px',
            borderRadius: '4px',
            border: '1px solid var(--border)',
            color: 'var(--text-2)'
          }}>
            OAuth Mode: <strong>{publishingMode}</strong>
          </span>
          <span style={{ fontSize: '12px', color: 'var(--text-3)' }}>
            Superadmin: <strong>{user?.email}</strong>
          </span>
        </div>
      </header>

      {/* Main Content Area */}
      <div style={{ maxWidth: '1200px', margin: '0 auto', padding: '24px' }}>
        {/* Navigation Tabs */}
        <div style={{
          display: 'flex',
          gap: '8px',
          borderBottom: '1px solid var(--border)',
          marginBottom: '20px'
        }}>
          <button
            onClick={() => setActiveTab('requests')}
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '8px',
              padding: '10px 16px',
              background: 'transparent',
              border: 'none',
              borderBottom: activeTab === 'requests' ? '2px solid var(--primary)' : '2px solid transparent',
              color: activeTab === 'requests' ? 'var(--text)' : 'var(--text-2)',
              fontSize: '13.5px',
              fontWeight: 600,
              cursor: 'pointer'
            }}
          >
            <UserCheck size={16} />
            Signup Requests
            {requests.length > 0 && (
              <span style={{
                background: 'var(--primary-bg)',
                color: 'var(--primary)',
                fontSize: '11px',
                padding: '2px 6px',
                borderRadius: '4px',
                fontWeight: 700
              }}>
                {requests.length}
              </span>
            )}
          </button>

          <button
            onClick={() => setActiveTab('users')}
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '8px',
              padding: '10px 16px',
              background: 'transparent',
              border: 'none',
              borderBottom: activeTab === 'users' ? '2px solid var(--primary)' : '2px solid transparent',
              color: activeTab === 'users' ? 'var(--text)' : 'var(--text-2)',
              fontSize: '13.5px',
              fontWeight: 600,
              cursor: 'pointer'
            }}
          >
            <Users size={16} />
            User Directory
          </button>

          <button
            onClick={() => setActiveTab('queue')}
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '8px',
              padding: '10px 16px',
              background: 'transparent',
              border: 'none',
              borderBottom: activeTab === 'queue' ? '2px solid var(--primary)' : '2px solid transparent',
              color: activeTab === 'queue' ? 'var(--text)' : 'var(--text-2)',
              fontSize: '13.5px',
              fontWeight: 600,
              cursor: 'pointer'
            }}
          >
            <Activity size={16} />
            Queue & Workers
            {queueData?.open_failures > 0 && (
              <span style={{
                background: 'rgba(239, 68, 68, 0.15)',
                color: '#ef4444',
                fontSize: '11px',
                padding: '2px 6px',
                borderRadius: '4px',
                fontWeight: 700
              }}>
                {queueData.open_failures}
              </span>
            )}
          </button>

          <button
            onClick={() => setActiveTab('ai')}
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '8px',
              padding: '10px 16px',
              background: 'transparent',
              border: 'none',
              borderBottom: activeTab === 'ai' ? '2px solid var(--primary)' : '2px solid transparent',
              color: activeTab === 'ai' ? 'var(--text)' : 'var(--text-2)',
              fontSize: '13.5px',
              fontWeight: 600,
              cursor: 'pointer'
            }}
          >
            <BrainCircuit size={16} />
            AI Usage & Reliability
          </button>

          <button
            onClick={() => setActiveTab('context')}
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '8px',
              padding: '10px 16px',
              background: 'transparent',
              border: 'none',
              borderBottom: activeTab === 'context' ? '2px solid var(--primary)' : '2px solid transparent',
              color: activeTab === 'context' ? 'var(--text)' : 'var(--text-2)',
              fontSize: '13.5px',
              fontWeight: 600,
              cursor: 'pointer'
            }}
          >
            <Database size={16} />
            Context Store
          </button>

          <button
            onClick={() => setActiveTab('audit')}
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '8px',
              padding: '10px 16px',
              background: 'transparent',
              border: 'none',
              borderBottom: activeTab === 'audit' ? '2px solid var(--primary)' : '2px solid transparent',
              color: activeTab === 'audit' ? 'var(--text)' : 'var(--text-2)',
              fontSize: '13.5px',
              fontWeight: 600,
              cursor: 'pointer'
            }}
          >
            <FileText size={16} />
            Audit Log
          </button>

          <button
            onClick={() => setActiveTab('system')}
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '8px',
              padding: '10px 16px',
              background: 'transparent',
              border: 'none',
              borderBottom: activeTab === 'system' ? '2px solid var(--primary)' : '2px solid transparent',
              color: activeTab === 'system' ? 'var(--text)' : 'var(--text-2)',
              fontSize: '13.5px',
              fontWeight: 600,
              cursor: 'pointer'
            }}
          >
            <Server size={16} />
            System Monitor
          </button>
        </div>

        {/* ── Tab 1: Signup Requests ───────────────────────────────────────── */}
        {activeTab === 'requests' && (
          <div>
            <div style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              marginBottom: '16px'
            }}>
              <div>
                <h2 style={{ fontSize: '16px', fontWeight: 700, margin: 0 }}>
                  Pending Requests
                </h2>
                <p style={{ fontSize: '12.5px', color: 'var(--text-2)', margin: '4px 0 0' }}>
                  Review and approve access for incoming users. Approved users are provisioned with an isolated organization.
                </p>
              </div>
              <button
                onClick={loadRequests}
                disabled={loadingRequests}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '6px',
                  padding: '7px 12px',
                  background: 'var(--surface)',
                  border: '1px solid var(--border)',
                  borderRadius: '6px',
                  fontSize: '12px',
                  color: 'var(--text)',
                  cursor: 'pointer'
                }}
              >
                <RefreshCw size={13} className={loadingRequests ? 'animate-spin' : ''} />
                Refresh
              </button>
            </div>

            {loadingRequests ? (
              <div style={{
                background: 'var(--surface)',
                border: '1px solid var(--border)',
                borderRadius: '6px',
                padding: '40px',
                textAlign: 'center',
                color: 'var(--text-3)',
                fontSize: '13px'
              }}>
                Loading requests...
              </div>
            ) : requests.length === 0 ? (
              <div style={{
                background: 'var(--surface)',
                border: '1px solid var(--border)',
                borderRadius: '6px',
                padding: '48px 24px',
                textAlign: 'center'
              }}>
                <UserCheck size={32} style={{ color: 'var(--text-3)', marginBottom: '12px' }} />
                <div style={{ fontSize: '14px', fontWeight: 600, color: 'var(--text)' }}>
                  No pending signup requests
                </div>
                <div style={{ fontSize: '12.5px', color: 'var(--text-3)', marginTop: '4px' }}>
                  When someone signs in with Google without an account, their request will appear here for review.
                </div>
              </div>
            ) : (
              <div style={{
                background: 'var(--surface)',
                border: '1px solid var(--border)',
                borderRadius: '6px',
                overflow: 'hidden'
              }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '13px' }}>
                  <thead>
                    <tr style={{ background: 'var(--surface2)', borderBottom: '1px solid var(--border)', color: 'var(--text-2)' }}>
                      <th style={{ padding: '12px 16px', fontWeight: 600 }}>Requester</th>
                      <th style={{ padding: '12px 16px', fontWeight: 600 }}>Email</th>
                      <th style={{ padding: '12px 16px', fontWeight: 600 }}>Requested Time</th>
                      <th style={{ padding: '12px 16px', fontWeight: 600, textAlign: 'right' }}>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {requests.map((req) => (
                      <tr key={req.id} style={{ borderBottom: '1px solid var(--border)' }}>
                        <td style={{ padding: '12px 16px' }}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                            {req.picture_url ? (
                              <img
                                src={req.picture_url}
                                alt=""
                                style={{ width: 28, height: 28, borderRadius: '50%' }}
                              />
                            ) : (
                              <div style={{
                                width: 28,
                                height: 28,
                                borderRadius: '50%',
                                background: 'var(--surface2)',
                                display: 'flex',
                                alignItems: 'center',
                                justifyContent: 'center',
                                fontSize: '12px',
                                fontWeight: 700,
                                color: 'var(--text)'
                              }}>
                                {req.full_name?.charAt(0) || req.email?.charAt(0)}
                              </div>
                            )}
                            <span style={{ fontWeight: 600, color: 'var(--text)' }}>
                              {req.full_name || 'Anonymous User'}
                            </span>
                          </div>
                        </td>
                        <td style={{ padding: '12px 16px', color: 'var(--text-2)' }}>
                          {req.email}
                        </td>
                        <td style={{ padding: '12px 16px', color: 'var(--text-3)', fontSize: '12px' }}>
                          {req.requested_at ? new Date(req.requested_at).toLocaleString() : 'N/A'}
                        </td>
                        <td style={{ padding: '12px 16px', textAlign: 'right' }}>
                          <div style={{ display: 'inline-flex', gap: '8px' }}>
                            <button
                              onClick={() => openApproveModal(req)}
                              style={{
                                display: 'inline-flex',
                                alignItems: 'center',
                                gap: '4px',
                                padding: '6px 12px',
                                background: 'var(--primary)',
                                color: 'white',
                                border: 'none',
                                borderRadius: '4px',
                                fontSize: '12px',
                                fontWeight: 600,
                                cursor: 'pointer'
                              }}
                            >
                              <Check size={13} />
                              Approve
                            </button>
                            <button
                              onClick={() => openRejectModal(req)}
                              style={{
                                display: 'inline-flex',
                                alignItems: 'center',
                                gap: '4px',
                                padding: '6px 12px',
                                background: 'transparent',
                                color: '#ef4444',
                                border: '1px solid rgba(239, 68, 68, 0.3)',
                                borderRadius: '4px',
                                fontSize: '12px',
                                fontWeight: 600,
                                cursor: 'pointer'
                              }}
                            >
                              <X size={13} />
                              Reject
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
        {/* ── Tab 7: System Monitor (Spec 06 §11) ───────────────────────────── */}
        {activeTab === 'system' && (
          <div>
            <div style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              marginBottom: '20px'
            }}>
              <div>
                <h2 style={{ fontSize: '18px', fontWeight: 700, margin: '0 0 4px 0', color: 'var(--text)' }}>
                  System & Infrastructure Monitor
                </h2>
                <p style={{ fontSize: '13px', color: 'var(--text-3)', margin: 0 }}>
                  Host resource metrics, Docker container states, Celery queue depths, and Google 100-user ledger.
                </p>
              </div>
              <button
                onClick={loadSystemOverview}
                disabled={loadingSystem}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '6px',
                  padding: '7px 12px',
                  background: 'var(--surface2)',
                  border: '1px solid var(--border)',
                  borderRadius: '6px',
                  color: 'var(--text)',
                  fontSize: '12.5px',
                  fontWeight: 600,
                  cursor: 'pointer'
                }}
              >
                <RefreshCw size={14} className={loadingSystem ? 'animate-spin' : ''} />
                Refresh Metrics
              </button>
            </div>

            {loadingSystem ? (
              <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-3)' }}>
                Loading system metrics...
              </div>
            ) : !systemOverview ? (
              <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-3)' }}>
                No system metrics available.
              </div>
            ) : (
              <div>
                {/* 1. Host Resource Metrics Cards */}
                <div style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
                  gap: '14px',
                  marginBottom: '24px'
                }}>
                  {/* RAM */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      RAM USAGE
                    </div>
                    <div style={{
                      fontSize: '22px',
                      fontWeight: 700,
                      color: (systemOverview.host?.system?.memory?.percent || 0) > 85 ? '#ef4444' : 'var(--text)'
                    }}>
                      {systemOverview.host?.system?.memory?.percent || 0}%
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '4px' }}>
                      {systemOverview.host?.system?.memory?.used_mb || 0} / {systemOverview.host?.system?.memory?.total_mb || 0} MB
                    </div>
                  </div>

                  {/* Swap */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      SWAP USAGE
                    </div>
                    <div style={{
                      fontSize: '22px',
                      fontWeight: 700,
                      color: (systemOverview.host?.system?.swap?.percent || 0) > 50 ? '#ef4444' : 'var(--text)'
                    }}>
                      {systemOverview.host?.system?.swap?.percent || 0}%
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '4px' }}>
                      {systemOverview.host?.system?.swap?.used_mb || 0} / {systemOverview.host?.system?.swap?.total_mb || 0} MB
                    </div>
                  </div>

                  {/* Disk */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      DISK STORAGE
                    </div>
                    <div style={{
                      fontSize: '22px',
                      fontWeight: 700,
                      color: (systemOverview.host?.system?.disk?.percent || 0) > 80 ? '#ef4444' : 'var(--text)'
                    }}>
                      {systemOverview.host?.system?.disk?.percent || 0}%
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '4px' }}>
                      {systemOverview.host?.system?.disk?.used_gb || 0} / {systemOverview.host?.system?.disk?.total_gb || 0} GB
                    </div>
                  </div>

                  {/* Last Backup */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      LAST BACKUP
                    </div>
                    <div style={{
                      fontSize: '15px',
                      fontWeight: 700,
                      color: systemOverview.host?.last_backup?.status === 'success' ? '#10b981' : '#ef4444',
                      textTransform: 'capitalize'
                    }}>
                      {systemOverview.host?.last_backup?.status || 'No backup yet'}
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '6px' }}>
                      {systemOverview.host?.last_backup?.timestamp ? new Date(systemOverview.host.last_backup.timestamp).toLocaleString() : '—'}
                    </div>
                  </div>

                  {/* Google 100-User Ledger */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      GOOGLE USER LEDGER
                    </div>
                    <div style={{
                      fontSize: '22px',
                      fontWeight: 700,
                      color: systemOverview.google_ledger?.warning_active ? '#f59e0b' : 'var(--text)'
                    }}>
                      {systemOverview.google_ledger?.connected_count || 0} / 100
                    </div>
                    <div style={{ fontSize: '11.5px', color: systemOverview.google_ledger?.warning_active ? '#f59e0b' : 'var(--text-3)', marginTop: '4px' }}>
                      {systemOverview.google_ledger?.warning_active ? 'Warning: Limit Approaching' : 'Cap: 100 test accounts'}
                    </div>
                  </div>
                </div>

                {/* 2. Operations & Queues Grid */}
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px', marginBottom: '24px' }}>
                  {/* Queues */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '18px'
                  }}>
                    <div style={{ fontSize: '14px', fontWeight: 600, color: 'var(--text)', marginBottom: '14px' }}>
                      Celery Queue Depths
                    </div>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                      {Object.entries(systemOverview.application?.queue_depths || {}).map(([q, depth]) => (
                        <div key={q} style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          padding: '6px 10px',
                          background: 'var(--surface2)',
                          borderRadius: '4px',
                          fontSize: '12.5px'
                        }}>
                          <span style={{ fontWeight: 500, color: 'var(--text)' }}>{q}</span>
                          <span style={{ fontWeight: 600, color: depth > 0 ? 'var(--primary)' : 'var(--text-3)' }}>
                            {depth} tasks
                          </span>
                        </div>
                      ))}
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '12px' }}>
                      Worker Heartbeat: {systemOverview.application?.worker_heartbeat_age_sec !== null ? `${systemOverview.application?.worker_heartbeat_age_sec}s ago` : 'offline'}
                    </div>
                  </div>

                  {/* Application Metrics */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '18px'
                  }}>
                    <div style={{ fontSize: '14px', fontWeight: 600, color: 'var(--text)', marginBottom: '14px' }}>
                      Application Health & Services
                    </div>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 10px', background: 'var(--surface2)', borderRadius: '4px', fontSize: '12.5px' }}>
                        <span style={{ color: 'var(--text)' }}>Open Task Failures (DLQ)</span>
                        <span style={{ fontWeight: 600, color: (systemOverview.application?.open_task_failures || 0) > 0 ? '#ef4444' : '#10b981' }}>
                          {systemOverview.application?.open_task_failures || 0}
                        </span>
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 10px', background: 'var(--surface2)', borderRadius: '4px', fontSize: '12.5px' }}>
                        <span style={{ color: 'var(--text)' }}>Actions Outcome Unknown</span>
                        <span style={{ fontWeight: 600, color: (systemOverview.application?.outcome_unknown_count || 0) > 0 ? '#f59e0b' : 'var(--text-3)' }}>
                          {systemOverview.application?.outcome_unknown_count || 0}
                        </span>
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 10px', background: 'var(--surface2)', borderRadius: '4px', fontSize: '12.5px' }}>
                        <span style={{ color: 'var(--text)' }}>Redis Memory</span>
                        <span style={{ fontWeight: 600, color: 'var(--text)' }}>
                          {systemOverview.application?.redis_memory?.used_human || 'N/A'} / {systemOverview.application?.redis_memory?.max_human || '150M'}
                        </span>
                      </div>
                    </div>
                  </div>
                </div>

                {/* 3. Google 100-User Ledger Table */}
                <div style={{
                  background: 'var(--surface)',
                  border: '1px solid var(--border)',
                  borderRadius: '8px',
                  overflow: 'hidden'
                }}>
                  <div style={{ padding: '14px 18px', borderBottom: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <div style={{ fontSize: '14px', fontWeight: 600, color: 'var(--text)' }}>
                      Connected Google Accounts ({systemOverview.google_ledger?.connected_count || 0} / 100)
                    </div>
                    {systemOverview.google_ledger?.warning_active && (
                      <span style={{ fontSize: '12px', color: '#f59e0b', fontWeight: 600, display: 'flex', alignItems: 'center', gap: '4px' }}>
                        <AlertTriangle size={14} /> Reached 80% of test user limit
                      </span>
                    )}
                  </div>
                  <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12.5px' }}>
                    <thead>
                      <tr style={{ background: 'var(--surface2)', borderBottom: '1px solid var(--border)', textAlign: 'left', color: 'var(--text-3)' }}>
                        <th style={{ padding: '8px 14px' }}>Google Account Email</th>
                        <th style={{ padding: '8px 14px' }}>Google Subject ID</th>
                        <th style={{ padding: '8px 14px' }}>First Connected</th>
                        <th style={{ padding: '8px 14px' }}>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(systemOverview.google_ledger?.accounts || []).map((acc, idx) => (
                        <tr key={idx} style={{ borderBottom: '1px solid var(--border)' }}>
                          <td style={{ padding: '8px 14px', fontWeight: 500, color: 'var(--text)' }}>{acc.email}</td>
                          <td style={{ padding: '8px 14px', fontFamily: 'monospace', color: 'var(--text-3)', fontSize: '11.5px' }}>{acc.google_subject_id}</td>
                          <td style={{ padding: '8px 14px', color: 'var(--text-3)' }}>
                            {acc.created_at ? new Date(acc.created_at).toLocaleDateString() : '—'}
                          </td>
                          <td style={{ padding: '8px 14px' }}>
                            <span style={{ fontSize: '11px', padding: '2px 6px', background: 'var(--surface2)', borderRadius: '4px', textTransform: 'capitalize' }}>
                              {acc.status}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}

        {/* ── Tab 3: Queue & Dead Letters (Spec 03 §9) ───────────────────────── */}
        {activeTab === 'queue' && (
          <div>
            <div style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              marginBottom: '20px'
            }}>
              <div>
                <h2 style={{ fontSize: '18px', fontWeight: 600, color: 'var(--text)', margin: 0 }}>
                  Job Queue & Worker Health
                </h2>
                <p style={{ fontSize: '13px', color: 'var(--text-3)', margin: '4px 0 0 0' }}>
                  Celery background pipeline, worker heartbeats, and dead-letter failure ledger.
                </p>
              </div>

              <button
                onClick={loadQueue}
                disabled={loadingQueue}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '6px',
                  padding: '7px 12px',
                  background: 'var(--surface)',
                  border: '1px solid var(--border)',
                  borderRadius: '6px',
                  color: 'var(--text-2)',
                  fontSize: '12.5px',
                  cursor: 'pointer'
                }}
              >
                <RefreshCw size={13} className={loadingQueue ? 'animate-spin' : ''} />
                Refresh
              </button>
            </div>

            {loadingQueue && !queueData && (
              <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-3)' }}>
                Loading queue metrics...
              </div>
            )}

            {queueData && (
              <>
                {/* Metric Summary Cards */}
                <div style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
                  gap: '12px',
                  marginBottom: '24px'
                }}>
                  {/* Worker Status Card */}
                  <div style={{
                    padding: '14px 16px',
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px'
                  }}>
                    <div style={{ fontSize: '11px', fontWeight: 600, color: 'var(--text-3)', textTransform: 'uppercase' }}>
                      Worker Heartbeat
                    </div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginTop: '6px' }}>
                      <span style={{
                        display: 'inline-block',
                        width: '8px',
                        height: '8px',
                        borderRadius: '50%',
                        background: queueData.worker_heartbeat_age_seconds !== null && queueData.worker_heartbeat_age_seconds <= 90 ? '#10b981' : '#ef4444'
                      }} />
                      <span style={{ fontSize: '15px', fontWeight: 600, color: 'var(--text)' }}>
                        {queueData.worker_heartbeat_age_seconds !== null && queueData.worker_heartbeat_age_seconds <= 90
                          ? `Online (${queueData.worker_heartbeat_age_seconds}s ago)`
                          : (queueData.worker_heartbeat_age_seconds !== null ? `Offline (${queueData.worker_heartbeat_age_seconds}s ago)` : 'Offline (No heartbeat)')}
                      </span>
                    </div>
                  </div>

                  {/* Open Failures Card */}
                  <div style={{
                    padding: '14px 16px',
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px'
                  }}>
                    <div style={{ fontSize: '11px', fontWeight: 600, color: 'var(--text-3)', textTransform: 'uppercase' }}>
                      Dead Letters
                    </div>
                    <div style={{ fontSize: '20px', fontWeight: 700, marginTop: '4px', color: queueData.open_failures > 0 ? '#ef4444' : 'var(--text)' }}>
                      {queueData.open_failures}
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '2px' }}>
                      unresolved task failures
                    </div>
                  </div>

                  {/* Unknown Outcomes Card */}
                  <div style={{
                    padding: '14px 16px',
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px'
                  }}>
                    <div style={{ fontSize: '11px', fontWeight: 600, color: 'var(--text-3)', textTransform: 'uppercase' }}>
                      Unknown Outcomes
                    </div>
                    <div style={{ fontSize: '20px', fontWeight: 700, marginTop: '4px', color: queueData.unknown_outcomes > 0 ? '#f59e0b' : 'var(--text)' }}>
                      {queueData.unknown_outcomes}
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '2px' }}>
                      actions requiring inspection
                    </div>
                  </div>

                  {/* Redis Memory Card */}
                  <div style={{
                    padding: '14px 16px',
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px'
                  }}>
                    <div style={{ fontSize: '11px', fontWeight: 600, color: 'var(--text-3)', textTransform: 'uppercase' }}>
                      Redis Memory
                    </div>
                    <div style={{ fontSize: '15px', fontWeight: 600, marginTop: '6px', color: 'var(--text)' }}>
                      {queueData.redis_memory?.used_memory_human || 'N/A'}
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '2px' }}>
                      Peak: {queueData.redis_memory?.used_memory_peak_human || 'N/A'}
                    </div>
                  </div>
                </div>

                {/* Queue Priority Depths */}
                <div style={{
                  padding: '16px',
                  background: 'var(--surface)',
                  border: '1px solid var(--border)',
                  borderRadius: '8px',
                  marginBottom: '24px'
                }}>
                  <div style={{ fontSize: '12px', fontWeight: 600, color: 'var(--text-3)', textTransform: 'uppercase', marginBottom: '12px' }}>
                    Queue Depths (Priority Order)
                  </div>
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: '16px' }}>
                    {Object.entries(queueData.queues || {}).map(([qName, count]) => (
                      <div key={qName} style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                        <span style={{ fontSize: '13px', fontWeight: 500, color: 'var(--text-2)', textTransform: 'capitalize' }}>
                          {qName}:
                        </span>
                        <span style={{
                          padding: '2px 8px',
                          borderRadius: '4px',
                          fontSize: '12px',
                          fontWeight: 700,
                          background: count > 0 ? 'var(--primary-bg)' : 'var(--surface2)',
                          color: count > 0 ? 'var(--primary)' : 'var(--text-3)',
                          border: '1px solid var(--border)'
                        }}>
                          {count}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Dead Letters Table */}
                <div style={{
                  background: 'var(--surface)',
                  border: '1px solid var(--border)',
                  borderRadius: '8px',
                  overflow: 'hidden'
                }}>
                  <div style={{
                    padding: '14px 16px',
                    borderBottom: '1px solid var(--border)',
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center'
                  }}>
                    <span style={{ fontSize: '13px', fontWeight: 600, color: 'var(--text)' }}>
                      Dead Letter Failures ({queueData.recent_failures?.length || 0})
                    </span>
                  </div>

                  {(!queueData.recent_failures || queueData.recent_failures.length === 0) ? (
                    <div style={{ padding: '32px', textAlign: 'center', color: 'var(--text-3)', fontSize: '13px' }}>
                      No open task failures recorded. The queue is healthy.
                    </div>
                  ) : (
                    <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '12.5px' }}>
                      <thead>
                        <tr style={{ borderBottom: '1px solid var(--border)', background: 'var(--surface2)' }}>
                          <th style={{ padding: '10px 14px', fontWeight: 600, color: 'var(--text-3)' }}>Task</th>
                          <th style={{ padding: '10px 14px', fontWeight: 600, color: 'var(--text-3)' }}>Exception</th>
                          <th style={{ padding: '10px 14px', fontWeight: 600, color: 'var(--text-3)' }}>Failed At</th>
                          <th style={{ padding: '10px 14px', fontWeight: 600, color: 'var(--text-3)', textAlign: 'right' }}>Actions</th>
                        </tr>
                      </thead>
                      <tbody>
                        {queueData.recent_failures.map((f) => {
                          const canRequeue = f.task_name.includes('poll_gmail_connection') || f.task_name.includes('process_email');
                          return (
                            <tr key={f.id} style={{ borderBottom: '1px solid var(--border)' }}>
                              <td style={{ padding: '10px 14px', color: 'var(--text)' }}>
                                <div style={{ fontWeight: 600 }}>{f.task_name.split('.').pop()}</div>
                                <div style={{ fontSize: '11px', color: 'var(--text-3)' }}>ID: {f.task_id.slice(0, 8)}...</div>
                              </td>
                              <td style={{ padding: '10px 14px', color: 'var(--text-2)' }}>
                                <div style={{ color: '#ef4444', fontWeight: 500 }}>{f.exception_type}</div>
                                <div style={{ fontSize: '11px', color: 'var(--text-3)', maxWidth: '360px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                                  {f.exception_message}
                                </div>
                              </td>
                              <td style={{ padding: '10px 14px', color: 'var(--text-3)', fontSize: '11.5px', whiteSpace: 'nowrap' }}>
                                {f.failed_at ? new Date(f.failed_at).toLocaleTimeString() : 'N/A'}
                              </td>
                              <td style={{ padding: '10px 14px', textAlign: 'right', whiteSpace: 'nowrap' }}>
                                <div style={{ display: 'flex', gap: '6px', justifyContent: 'flex-end' }}>
                                  {canRequeue && (
                                    <button
                                      onClick={() => handleRequeueFailure(f.id)}
                                      disabled={actionInProgress[f.id]}
                                      style={{
                                        display: 'flex',
                                        alignItems: 'center',
                                        gap: '4px',
                                        padding: '4px 8px',
                                        background: 'var(--surface2)',
                                        border: '1px solid var(--border)',
                                        borderRadius: '4px',
                                        color: 'var(--primary)',
                                        fontSize: '11.5px',
                                        cursor: 'pointer'
                                      }}
                                    >
                                      <RotateCcw size={11} />
                                      Requeue
                                    </button>
                                  )}
                                  <button
                                    onClick={() => handleResolveFailure(f.id)}
                                    disabled={actionInProgress[f.id]}
                                    style={{
                                      padding: '4px 8px',
                                      background: 'var(--surface2)',
                                      border: '1px solid var(--border)',
                                      borderRadius: '4px',
                                      color: 'var(--text-2)',
                                      fontSize: '11.5px',
                                      cursor: 'pointer'
                                    }}
                                  >
                                    Resolve
                                  </button>
                                </div>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  )}
                </div>
              </>
            )}
          </div>
        )}
        {/* ── Tab 7: System Monitor (Spec 06 §11) ───────────────────────────── */}
        {activeTab === 'system' && (
          <div>
            <div style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              marginBottom: '20px'
            }}>
              <div>
                <h2 style={{ fontSize: '18px', fontWeight: 700, margin: '0 0 4px 0', color: 'var(--text)' }}>
                  System & Infrastructure Monitor
                </h2>
                <p style={{ fontSize: '13px', color: 'var(--text-3)', margin: 0 }}>
                  Host resource metrics, Docker container states, Celery queue depths, and Google 100-user ledger.
                </p>
              </div>
              <button
                onClick={loadSystemOverview}
                disabled={loadingSystem}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '6px',
                  padding: '7px 12px',
                  background: 'var(--surface2)',
                  border: '1px solid var(--border)',
                  borderRadius: '6px',
                  color: 'var(--text)',
                  fontSize: '12.5px',
                  fontWeight: 600,
                  cursor: 'pointer'
                }}
              >
                <RefreshCw size={14} className={loadingSystem ? 'animate-spin' : ''} />
                Refresh Metrics
              </button>
            </div>

            {loadingSystem ? (
              <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-3)' }}>
                Loading system metrics...
              </div>
            ) : !systemOverview ? (
              <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-3)' }}>
                No system metrics available.
              </div>
            ) : (
              <div>
                {/* 1. Host Resource Metrics Cards */}
                <div style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
                  gap: '14px',
                  marginBottom: '24px'
                }}>
                  {/* RAM */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      RAM USAGE
                    </div>
                    <div style={{
                      fontSize: '22px',
                      fontWeight: 700,
                      color: (systemOverview.host?.system?.memory?.percent || 0) > 85 ? '#ef4444' : 'var(--text)'
                    }}>
                      {systemOverview.host?.system?.memory?.percent || 0}%
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '4px' }}>
                      {systemOverview.host?.system?.memory?.used_mb || 0} / {systemOverview.host?.system?.memory?.total_mb || 0} MB
                    </div>
                  </div>

                  {/* Swap */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      SWAP USAGE
                    </div>
                    <div style={{
                      fontSize: '22px',
                      fontWeight: 700,
                      color: (systemOverview.host?.system?.swap?.percent || 0) > 50 ? '#ef4444' : 'var(--text)'
                    }}>
                      {systemOverview.host?.system?.swap?.percent || 0}%
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '4px' }}>
                      {systemOverview.host?.system?.swap?.used_mb || 0} / {systemOverview.host?.system?.swap?.total_mb || 0} MB
                    </div>
                  </div>

                  {/* Disk */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      DISK STORAGE
                    </div>
                    <div style={{
                      fontSize: '22px',
                      fontWeight: 700,
                      color: (systemOverview.host?.system?.disk?.percent || 0) > 80 ? '#ef4444' : 'var(--text)'
                    }}>
                      {systemOverview.host?.system?.disk?.percent || 0}%
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '4px' }}>
                      {systemOverview.host?.system?.disk?.used_gb || 0} / {systemOverview.host?.system?.disk?.total_gb || 0} GB
                    </div>
                  </div>

                  {/* Last Backup */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      LAST BACKUP
                    </div>
                    <div style={{
                      fontSize: '15px',
                      fontWeight: 700,
                      color: systemOverview.host?.last_backup?.status === 'success' ? '#10b981' : '#ef4444',
                      textTransform: 'capitalize'
                    }}>
                      {systemOverview.host?.last_backup?.status || 'No backup yet'}
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '6px' }}>
                      {systemOverview.host?.last_backup?.timestamp ? new Date(systemOverview.host.last_backup.timestamp).toLocaleString() : '—'}
                    </div>
                  </div>

                  {/* Google 100-User Ledger */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      GOOGLE USER LEDGER
                    </div>
                    <div style={{
                      fontSize: '22px',
                      fontWeight: 700,
                      color: systemOverview.google_ledger?.warning_active ? '#f59e0b' : 'var(--text)'
                    }}>
                      {systemOverview.google_ledger?.connected_count || 0} / 100
                    </div>
                    <div style={{ fontSize: '11.5px', color: systemOverview.google_ledger?.warning_active ? '#f59e0b' : 'var(--text-3)', marginTop: '4px' }}>
                      {systemOverview.google_ledger?.warning_active ? 'Warning: Limit Approaching' : 'Cap: 100 test accounts'}
                    </div>
                  </div>
                </div>

                {/* 2. Operations & Queues Grid */}
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px', marginBottom: '24px' }}>
                  {/* Queues */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '18px'
                  }}>
                    <div style={{ fontSize: '14px', fontWeight: 600, color: 'var(--text)', marginBottom: '14px' }}>
                      Celery Queue Depths
                    </div>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                      {Object.entries(systemOverview.application?.queue_depths || {}).map(([q, depth]) => (
                        <div key={q} style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          padding: '6px 10px',
                          background: 'var(--surface2)',
                          borderRadius: '4px',
                          fontSize: '12.5px'
                        }}>
                          <span style={{ fontWeight: 500, color: 'var(--text)' }}>{q}</span>
                          <span style={{ fontWeight: 600, color: depth > 0 ? 'var(--primary)' : 'var(--text-3)' }}>
                            {depth} tasks
                          </span>
                        </div>
                      ))}
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '12px' }}>
                      Worker Heartbeat: {systemOverview.application?.worker_heartbeat_age_sec !== null ? `${systemOverview.application?.worker_heartbeat_age_sec}s ago` : 'offline'}
                    </div>
                  </div>

                  {/* Application Metrics */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '18px'
                  }}>
                    <div style={{ fontSize: '14px', fontWeight: 600, color: 'var(--text)', marginBottom: '14px' }}>
                      Application Health & Services
                    </div>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 10px', background: 'var(--surface2)', borderRadius: '4px', fontSize: '12.5px' }}>
                        <span style={{ color: 'var(--text)' }}>Open Task Failures (DLQ)</span>
                        <span style={{ fontWeight: 600, color: (systemOverview.application?.open_task_failures || 0) > 0 ? '#ef4444' : '#10b981' }}>
                          {systemOverview.application?.open_task_failures || 0}
                        </span>
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 10px', background: 'var(--surface2)', borderRadius: '4px', fontSize: '12.5px' }}>
                        <span style={{ color: 'var(--text)' }}>Actions Outcome Unknown</span>
                        <span style={{ fontWeight: 600, color: (systemOverview.application?.outcome_unknown_count || 0) > 0 ? '#f59e0b' : 'var(--text-3)' }}>
                          {systemOverview.application?.outcome_unknown_count || 0}
                        </span>
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 10px', background: 'var(--surface2)', borderRadius: '4px', fontSize: '12.5px' }}>
                        <span style={{ color: 'var(--text)' }}>Redis Memory</span>
                        <span style={{ fontWeight: 600, color: 'var(--text)' }}>
                          {systemOverview.application?.redis_memory?.used_human || 'N/A'} / {systemOverview.application?.redis_memory?.max_human || '150M'}
                        </span>
                      </div>
                    </div>
                  </div>
                </div>

                {/* 3. Google 100-User Ledger Table */}
                <div style={{
                  background: 'var(--surface)',
                  border: '1px solid var(--border)',
                  borderRadius: '8px',
                  overflow: 'hidden'
                }}>
                  <div style={{ padding: '14px 18px', borderBottom: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <div style={{ fontSize: '14px', fontWeight: 600, color: 'var(--text)' }}>
                      Connected Google Accounts ({systemOverview.google_ledger?.connected_count || 0} / 100)
                    </div>
                    {systemOverview.google_ledger?.warning_active && (
                      <span style={{ fontSize: '12px', color: '#f59e0b', fontWeight: 600, display: 'flex', alignItems: 'center', gap: '4px' }}>
                        <AlertTriangle size={14} /> Reached 80% of test user limit
                      </span>
                    )}
                  </div>
                  <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12.5px' }}>
                    <thead>
                      <tr style={{ background: 'var(--surface2)', borderBottom: '1px solid var(--border)', textAlign: 'left', color: 'var(--text-3)' }}>
                        <th style={{ padding: '8px 14px' }}>Google Account Email</th>
                        <th style={{ padding: '8px 14px' }}>Google Subject ID</th>
                        <th style={{ padding: '8px 14px' }}>First Connected</th>
                        <th style={{ padding: '8px 14px' }}>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(systemOverview.google_ledger?.accounts || []).map((acc, idx) => (
                        <tr key={idx} style={{ borderBottom: '1px solid var(--border)' }}>
                          <td style={{ padding: '8px 14px', fontWeight: 500, color: 'var(--text)' }}>{acc.email}</td>
                          <td style={{ padding: '8px 14px', fontFamily: 'monospace', color: 'var(--text-3)', fontSize: '11.5px' }}>{acc.google_subject_id}</td>
                          <td style={{ padding: '8px 14px', color: 'var(--text-3)' }}>
                            {acc.created_at ? new Date(acc.created_at).toLocaleDateString() : '—'}
                          </td>
                          <td style={{ padding: '8px 14px' }}>
                            <span style={{ fontSize: '11px', padding: '2px 6px', background: 'var(--surface2)', borderRadius: '4px', textTransform: 'capitalize' }}>
                              {acc.status}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}

        {/* ── Tab 2: User Directory ────────────────────────────────────────── */}
        {activeTab === 'users' && (
          <div>
            <div style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              marginBottom: '16px'
            }}>
              <div>
                <h2 style={{ fontSize: '16px', fontWeight: 700, margin: 0 }}>
                  Registered Users
                </h2>
                <p style={{ fontSize: '12.5px', color: 'var(--text-2)', margin: '4px 0 0' }}>
                  Manage accounts and suspension states across all organizations.
                </p>
              </div>

              {/* Search bar */}
              <form onSubmit={handleSearchSubmit} style={{ display: 'flex', gap: '8px' }}>
                <div style={{ position: 'relative' }}>
                  <Search size={14} style={{
                    position: 'absolute',
                    left: '10px',
                    top: '50%',
                    transform: 'translateY(-50%)',
                    color: 'var(--text-3)'
                  }} />
                  <input
                    type="text"
                    placeholder="Search email or name..."
                    value={searchTerm}
                    onChange={(e) => setSearchTerm(e.target.value)}
                    style={{
                      padding: '7px 10px 7px 30px',
                      background: 'var(--surface)',
                      border: '1px solid var(--border)',
                      borderRadius: '6px',
                      fontSize: '12.5px',
                      color: 'var(--text)',
                      width: '240px'
                    }}
                  />
                </div>
                <button
                  type="submit"
                  style={{
                    padding: '7px 12px',
                    background: 'var(--surface2)',
                    border: '1px solid var(--border)',
                    borderRadius: '6px',
                    fontSize: '12.5px',
                    color: 'var(--text)',
                    cursor: 'pointer'
                  }}
                >
                  Search
                </button>
              </form>
            </div>

            {loadingUsers ? (
              <div style={{
                background: 'var(--surface)',
                border: '1px solid var(--border)',
                borderRadius: '6px',
                padding: '40px',
                textAlign: 'center',
                color: 'var(--text-3)',
                fontSize: '13px'
              }}>
                Loading users...
              </div>
            ) : usersList.length === 0 ? (
              <div style={{
                background: 'var(--surface)',
                border: '1px solid var(--border)',
                borderRadius: '6px',
                padding: '48px 24px',
                textAlign: 'center'
              }}>
                <Users size={32} style={{ color: 'var(--text-3)', marginBottom: '12px' }} />
                <div style={{ fontSize: '14px', fontWeight: 600, color: 'var(--text)' }}>
                  No users found
                </div>
              </div>
            ) : (
              <div style={{
                background: 'var(--surface)',
                border: '1px solid var(--border)',
                borderRadius: '6px',
                overflow: 'hidden'
              }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '13px' }}>
                  <thead>
                    <tr style={{ background: 'var(--surface2)', borderBottom: '1px solid var(--border)', color: 'var(--text-2)' }}>
                      <th style={{ padding: '12px 16px', fontWeight: 600 }}>User</th>
                      <th style={{ padding: '12px 16px', fontWeight: 600 }}>Organization</th>
                      <th style={{ padding: '12px 16px', fontWeight: 600 }}>Role</th>
                      <th style={{ padding: '12px 16px', fontWeight: 600 }}>Status</th>
                      <th style={{ padding: '12px 16px', fontWeight: 600 }}>Last Login</th>
                      <th style={{ padding: '12px 16px', fontWeight: 600, textAlign: 'right' }}>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {usersList.map((u) => {
                      const isSelf = String(u.id) === String(user?.id);
                      const isSuper = u.is_superadmin;
                      return (
                        <tr key={u.id} style={{ borderBottom: '1px solid var(--border)' }}>
                          <td style={{ padding: '12px 16px' }}>
                            <div style={{ fontWeight: 600, color: 'var(--text)' }}>{u.full_name || 'User'}</div>
                            <div style={{ fontSize: '12px', color: 'var(--text-3)' }}>{u.email}</div>
                          </td>
                          <td style={{ padding: '12px 16px', color: 'var(--text-2)' }}>
                            {u.organization?.name || 'Workspace'}
                          </td>
                          <td style={{ padding: '12px 16px' }}>
                            <span style={{
                              fontSize: '11px',
                              padding: '2px 6px',
                              borderRadius: '4px',
                              background: 'var(--surface2)',
                              border: '1px solid var(--border)',
                              textTransform: 'uppercase',
                              fontWeight: 600,
                              color: 'var(--text-2)'
                            }}>
                              {u.role}
                            </span>
                            {u.is_superadmin && (
                              <span style={{
                                marginLeft: '6px',
                                fontSize: '10.5px',
                                padding: '2px 6px',
                                borderRadius: '4px',
                                background: 'rgba(59, 130, 246, 0.1)',
                                color: '#3b82f6',
                                fontWeight: 700
                              }}>
                                SUPERADMIN
                              </span>
                            )}
                          </td>
                          <td style={{ padding: '12px 16px' }}>
                            {u.status === 'suspended' ? (
                              <span style={{
                                fontSize: '11.5px',
                                color: '#ef4444',
                                fontWeight: 600,
                                display: 'inline-flex',
                                alignItems: 'center',
                                gap: '4px'
                              }}>
                                <Slash size={12} />
                                Suspended
                              </span>
                            ) : (
                              <span style={{
                                fontSize: '11.5px',
                                color: 'var(--primary)',
                                fontWeight: 600
                              }}>
                                Active
                              </span>
                            )}
                          </td>
                          <td style={{ padding: '12px 16px', color: 'var(--text-3)', fontSize: '12px' }}>
                            {u.last_login_at ? new Date(u.last_login_at).toLocaleDateString() : 'Never'}
                          </td>
                          <td style={{ padding: '12px 16px', textAlign: 'right' }}>
                            {u.status === 'suspended' ? (
                              <button
                                onClick={() => handleUnsuspend(u)}
                                style={{
                                  padding: '5px 10px',
                                  background: 'var(--surface2)',
                                  border: '1px solid var(--border)',
                                  borderRadius: '4px',
                                  fontSize: '12px',
                                  color: 'var(--text)',
                                  fontWeight: 600,
                                  cursor: 'pointer'
                                }}
                              >
                                Unsuspend
                              </button>
                            ) : (
                              <button
                                onClick={() => openSuspendModal(u)}
                                disabled={isSelf || isSuper}
                                title={isSelf ? 'Cannot suspend self' : isSuper ? 'Cannot suspend superadmin' : ''}
                                style={{
                                  padding: '5px 10px',
                                  background: 'transparent',
                                  border: '1px solid var(--border)',
                                  borderRadius: '4px',
                                  fontSize: '12px',
                                  color: isSelf || isSuper ? 'var(--text-3)' : '#ef4444',
                                  cursor: isSelf || isSuper ? 'not-allowed' : 'pointer',
                                  opacity: isSelf || isSuper ? 0.5 : 1
                                }}
                              >
                                Suspend
                              </button>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
        {/* ── Tab 7: System Monitor (Spec 06 §11) ───────────────────────────── */}
        {activeTab === 'system' && (
          <div>
            <div style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              marginBottom: '20px'
            }}>
              <div>
                <h2 style={{ fontSize: '18px', fontWeight: 700, margin: '0 0 4px 0', color: 'var(--text)' }}>
                  System & Infrastructure Monitor
                </h2>
                <p style={{ fontSize: '13px', color: 'var(--text-3)', margin: 0 }}>
                  Host resource metrics, Docker container states, Celery queue depths, and Google 100-user ledger.
                </p>
              </div>
              <button
                onClick={loadSystemOverview}
                disabled={loadingSystem}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '6px',
                  padding: '7px 12px',
                  background: 'var(--surface2)',
                  border: '1px solid var(--border)',
                  borderRadius: '6px',
                  color: 'var(--text)',
                  fontSize: '12.5px',
                  fontWeight: 600,
                  cursor: 'pointer'
                }}
              >
                <RefreshCw size={14} className={loadingSystem ? 'animate-spin' : ''} />
                Refresh Metrics
              </button>
            </div>

            {loadingSystem ? (
              <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-3)' }}>
                Loading system metrics...
              </div>
            ) : !systemOverview ? (
              <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-3)' }}>
                No system metrics available.
              </div>
            ) : (
              <div>
                {/* 1. Host Resource Metrics Cards */}
                <div style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
                  gap: '14px',
                  marginBottom: '24px'
                }}>
                  {/* RAM */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      RAM USAGE
                    </div>
                    <div style={{
                      fontSize: '22px',
                      fontWeight: 700,
                      color: (systemOverview.host?.system?.memory?.percent || 0) > 85 ? '#ef4444' : 'var(--text)'
                    }}>
                      {systemOverview.host?.system?.memory?.percent || 0}%
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '4px' }}>
                      {systemOverview.host?.system?.memory?.used_mb || 0} / {systemOverview.host?.system?.memory?.total_mb || 0} MB
                    </div>
                  </div>

                  {/* Swap */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      SWAP USAGE
                    </div>
                    <div style={{
                      fontSize: '22px',
                      fontWeight: 700,
                      color: (systemOverview.host?.system?.swap?.percent || 0) > 50 ? '#ef4444' : 'var(--text)'
                    }}>
                      {systemOverview.host?.system?.swap?.percent || 0}%
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '4px' }}>
                      {systemOverview.host?.system?.swap?.used_mb || 0} / {systemOverview.host?.system?.swap?.total_mb || 0} MB
                    </div>
                  </div>

                  {/* Disk */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      DISK STORAGE
                    </div>
                    <div style={{
                      fontSize: '22px',
                      fontWeight: 700,
                      color: (systemOverview.host?.system?.disk?.percent || 0) > 80 ? '#ef4444' : 'var(--text)'
                    }}>
                      {systemOverview.host?.system?.disk?.percent || 0}%
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '4px' }}>
                      {systemOverview.host?.system?.disk?.used_gb || 0} / {systemOverview.host?.system?.disk?.total_gb || 0} GB
                    </div>
                  </div>

                  {/* Last Backup */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      LAST BACKUP
                    </div>
                    <div style={{
                      fontSize: '15px',
                      fontWeight: 700,
                      color: systemOverview.host?.last_backup?.status === 'success' ? '#10b981' : '#ef4444',
                      textTransform: 'capitalize'
                    }}>
                      {systemOverview.host?.last_backup?.status || 'No backup yet'}
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '6px' }}>
                      {systemOverview.host?.last_backup?.timestamp ? new Date(systemOverview.host.last_backup.timestamp).toLocaleString() : '—'}
                    </div>
                  </div>

                  {/* Google 100-User Ledger */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      GOOGLE USER LEDGER
                    </div>
                    <div style={{
                      fontSize: '22px',
                      fontWeight: 700,
                      color: systemOverview.google_ledger?.warning_active ? '#f59e0b' : 'var(--text)'
                    }}>
                      {systemOverview.google_ledger?.connected_count || 0} / 100
                    </div>
                    <div style={{ fontSize: '11.5px', color: systemOverview.google_ledger?.warning_active ? '#f59e0b' : 'var(--text-3)', marginTop: '4px' }}>
                      {systemOverview.google_ledger?.warning_active ? 'Warning: Limit Approaching' : 'Cap: 100 test accounts'}
                    </div>
                  </div>
                </div>

                {/* 2. Operations & Queues Grid */}
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px', marginBottom: '24px' }}>
                  {/* Queues */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '18px'
                  }}>
                    <div style={{ fontSize: '14px', fontWeight: 600, color: 'var(--text)', marginBottom: '14px' }}>
                      Celery Queue Depths
                    </div>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                      {Object.entries(systemOverview.application?.queue_depths || {}).map(([q, depth]) => (
                        <div key={q} style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          padding: '6px 10px',
                          background: 'var(--surface2)',
                          borderRadius: '4px',
                          fontSize: '12.5px'
                        }}>
                          <span style={{ fontWeight: 500, color: 'var(--text)' }}>{q}</span>
                          <span style={{ fontWeight: 600, color: depth > 0 ? 'var(--primary)' : 'var(--text-3)' }}>
                            {depth} tasks
                          </span>
                        </div>
                      ))}
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '12px' }}>
                      Worker Heartbeat: {systemOverview.application?.worker_heartbeat_age_sec !== null ? `${systemOverview.application?.worker_heartbeat_age_sec}s ago` : 'offline'}
                    </div>
                  </div>

                  {/* Application Metrics */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '18px'
                  }}>
                    <div style={{ fontSize: '14px', fontWeight: 600, color: 'var(--text)', marginBottom: '14px' }}>
                      Application Health & Services
                    </div>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 10px', background: 'var(--surface2)', borderRadius: '4px', fontSize: '12.5px' }}>
                        <span style={{ color: 'var(--text)' }}>Open Task Failures (DLQ)</span>
                        <span style={{ fontWeight: 600, color: (systemOverview.application?.open_task_failures || 0) > 0 ? '#ef4444' : '#10b981' }}>
                          {systemOverview.application?.open_task_failures || 0}
                        </span>
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 10px', background: 'var(--surface2)', borderRadius: '4px', fontSize: '12.5px' }}>
                        <span style={{ color: 'var(--text)' }}>Actions Outcome Unknown</span>
                        <span style={{ fontWeight: 600, color: (systemOverview.application?.outcome_unknown_count || 0) > 0 ? '#f59e0b' : 'var(--text-3)' }}>
                          {systemOverview.application?.outcome_unknown_count || 0}
                        </span>
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 10px', background: 'var(--surface2)', borderRadius: '4px', fontSize: '12.5px' }}>
                        <span style={{ color: 'var(--text)' }}>Redis Memory</span>
                        <span style={{ fontWeight: 600, color: 'var(--text)' }}>
                          {systemOverview.application?.redis_memory?.used_human || 'N/A'} / {systemOverview.application?.redis_memory?.max_human || '150M'}
                        </span>
                      </div>
                    </div>
                  </div>
                </div>

                {/* 3. Google 100-User Ledger Table */}
                <div style={{
                  background: 'var(--surface)',
                  border: '1px solid var(--border)',
                  borderRadius: '8px',
                  overflow: 'hidden'
                }}>
                  <div style={{ padding: '14px 18px', borderBottom: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <div style={{ fontSize: '14px', fontWeight: 600, color: 'var(--text)' }}>
                      Connected Google Accounts ({systemOverview.google_ledger?.connected_count || 0} / 100)
                    </div>
                    {systemOverview.google_ledger?.warning_active && (
                      <span style={{ fontSize: '12px', color: '#f59e0b', fontWeight: 600, display: 'flex', alignItems: 'center', gap: '4px' }}>
                        <AlertTriangle size={14} /> Reached 80% of test user limit
                      </span>
                    )}
                  </div>
                  <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12.5px' }}>
                    <thead>
                      <tr style={{ background: 'var(--surface2)', borderBottom: '1px solid var(--border)', textAlign: 'left', color: 'var(--text-3)' }}>
                        <th style={{ padding: '8px 14px' }}>Google Account Email</th>
                        <th style={{ padding: '8px 14px' }}>Google Subject ID</th>
                        <th style={{ padding: '8px 14px' }}>First Connected</th>
                        <th style={{ padding: '8px 14px' }}>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(systemOverview.google_ledger?.accounts || []).map((acc, idx) => (
                        <tr key={idx} style={{ borderBottom: '1px solid var(--border)' }}>
                          <td style={{ padding: '8px 14px', fontWeight: 500, color: 'var(--text)' }}>{acc.email}</td>
                          <td style={{ padding: '8px 14px', fontFamily: 'monospace', color: 'var(--text-3)', fontSize: '11.5px' }}>{acc.google_subject_id}</td>
                          <td style={{ padding: '8px 14px', color: 'var(--text-3)' }}>
                            {acc.created_at ? new Date(acc.created_at).toLocaleDateString() : '—'}
                          </td>
                          <td style={{ padding: '8px 14px' }}>
                            <span style={{ fontSize: '11px', padding: '2px 6px', background: 'var(--surface2)', borderRadius: '4px', textTransform: 'capitalize' }}>
                              {acc.status}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}

        {/* ── Tab 3: Queue & Dead Letters (Spec 03 §9) ───────────────────────── */}
        {activeTab === 'queue' && (
          <div>
            <div style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              marginBottom: '20px'
            }}>
              <div>
                <h2 style={{ fontSize: '18px', fontWeight: 600, color: 'var(--text)', margin: 0 }}>
                  Job Queue & Worker Health
                </h2>
                <p style={{ fontSize: '13px', color: 'var(--text-3)', margin: '4px 0 0 0' }}>
                  Celery background pipeline, worker heartbeats, and dead-letter failure ledger.
                </p>
              </div>

              <button
                onClick={loadQueue}
                disabled={loadingQueue}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '6px',
                  padding: '7px 12px',
                  background: 'var(--surface)',
                  border: '1px solid var(--border)',
                  borderRadius: '6px',
                  color: 'var(--text-2)',
                  fontSize: '12.5px',
                  cursor: 'pointer'
                }}
              >
                <RefreshCw size={13} className={loadingQueue ? 'animate-spin' : ''} />
                Refresh
              </button>
            </div>

            {loadingQueue && !queueData && (
              <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-3)' }}>
                Loading queue metrics...
              </div>
            )}

            {queueData && (
              <>
                {/* Metric Summary Cards */}
                <div style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
                  gap: '12px',
                  marginBottom: '24px'
                }}>
                  {/* Worker Status Card */}
                  <div style={{
                    padding: '14px 16px',
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px'
                  }}>
                    <div style={{ fontSize: '11px', fontWeight: 600, color: 'var(--text-3)', textTransform: 'uppercase' }}>
                      Worker Heartbeat
                    </div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginTop: '6px' }}>
                      <span style={{
                        display: 'inline-block',
                        width: '8px',
                        height: '8px',
                        borderRadius: '50%',
                        background: queueData.worker_heartbeat_age_seconds !== null && queueData.worker_heartbeat_age_seconds <= 90 ? '#10b981' : '#ef4444'
                      }} />
                      <span style={{ fontSize: '15px', fontWeight: 600, color: 'var(--text)' }}>
                        {queueData.worker_heartbeat_age_seconds !== null && queueData.worker_heartbeat_age_seconds <= 90
                          ? `Online (${queueData.worker_heartbeat_age_seconds}s ago)`
                          : (queueData.worker_heartbeat_age_seconds !== null ? `Offline (${queueData.worker_heartbeat_age_seconds}s ago)` : 'Offline (No heartbeat)')}
                      </span>
                    </div>
                  </div>

                  {/* Open Failures Card */}
                  <div style={{
                    padding: '14px 16px',
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px'
                  }}>
                    <div style={{ fontSize: '11px', fontWeight: 600, color: 'var(--text-3)', textTransform: 'uppercase' }}>
                      Dead Letters
                    </div>
                    <div style={{ fontSize: '20px', fontWeight: 700, marginTop: '4px', color: queueData.open_failures > 0 ? '#ef4444' : 'var(--text)' }}>
                      {queueData.open_failures}
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '2px' }}>
                      unresolved task failures
                    </div>
                  </div>

                  {/* Unknown Outcomes Card */}
                  <div style={{
                    padding: '14px 16px',
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px'
                  }}>
                    <div style={{ fontSize: '11px', fontWeight: 600, color: 'var(--text-3)', textTransform: 'uppercase' }}>
                      Unknown Outcomes
                    </div>
                    <div style={{ fontSize: '20px', fontWeight: 700, marginTop: '4px', color: queueData.unknown_outcomes > 0 ? '#f59e0b' : 'var(--text)' }}>
                      {queueData.unknown_outcomes}
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '2px' }}>
                      actions requiring inspection
                    </div>
                  </div>

                  {/* Redis Memory Card */}
                  <div style={{
                    padding: '14px 16px',
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px'
                  }}>
                    <div style={{ fontSize: '11px', fontWeight: 600, color: 'var(--text-3)', textTransform: 'uppercase' }}>
                      Redis Memory
                    </div>
                    <div style={{ fontSize: '15px', fontWeight: 600, marginTop: '6px', color: 'var(--text)' }}>
                      {queueData.redis_memory?.used_memory_human || 'N/A'}
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '2px' }}>
                      Peak: {queueData.redis_memory?.used_memory_peak_human || 'N/A'}
                    </div>
                  </div>
                </div>

                {/* Queue Priority Depths */}
                <div style={{
                  padding: '16px',
                  background: 'var(--surface)',
                  border: '1px solid var(--border)',
                  borderRadius: '8px',
                  marginBottom: '24px'
                }}>
                  <div style={{ fontSize: '12px', fontWeight: 600, color: 'var(--text-3)', textTransform: 'uppercase', marginBottom: '12px' }}>
                    Queue Depths (Priority Order)
                  </div>
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: '16px' }}>
                    {Object.entries(queueData.queues || {}).map(([qName, count]) => (
                      <div key={qName} style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                        <span style={{ fontSize: '13px', fontWeight: 500, color: 'var(--text-2)', textTransform: 'capitalize' }}>
                          {qName}:
                        </span>
                        <span style={{
                          padding: '2px 8px',
                          borderRadius: '4px',
                          fontSize: '12px',
                          fontWeight: 700,
                          background: count > 0 ? 'var(--primary-bg)' : 'var(--surface2)',
                          color: count > 0 ? 'var(--primary)' : 'var(--text-3)',
                          border: '1px solid var(--border)'
                        }}>
                          {count}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Dead Letters Table */}
                <div style={{
                  background: 'var(--surface)',
                  border: '1px solid var(--border)',
                  borderRadius: '8px',
                  overflow: 'hidden'
                }}>
                  <div style={{
                    padding: '14px 16px',
                    borderBottom: '1px solid var(--border)',
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center'
                  }}>
                    <span style={{ fontSize: '13px', fontWeight: 600, color: 'var(--text)' }}>
                      Dead Letter Failures ({queueData.recent_failures?.length || 0})
                    </span>
                  </div>

                  {(!queueData.recent_failures || queueData.recent_failures.length === 0) ? (
                    <div style={{ padding: '32px', textAlign: 'center', color: 'var(--text-3)', fontSize: '13px' }}>
                      No open task failures recorded. The queue is healthy.
                    </div>
                  ) : (
                    <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '12.5px' }}>
                      <thead>
                        <tr style={{ borderBottom: '1px solid var(--border)', background: 'var(--surface2)' }}>
                          <th style={{ padding: '10px 14px', fontWeight: 600, color: 'var(--text-3)' }}>Task</th>
                          <th style={{ padding: '10px 14px', fontWeight: 600, color: 'var(--text-3)' }}>Exception</th>
                          <th style={{ padding: '10px 14px', fontWeight: 600, color: 'var(--text-3)' }}>Failed At</th>
                          <th style={{ padding: '10px 14px', fontWeight: 600, color: 'var(--text-3)', textAlign: 'right' }}>Actions</th>
                        </tr>
                      </thead>
                      <tbody>
                        {queueData.recent_failures.map((f) => {
                          const canRequeue = f.task_name.includes('poll_gmail_connection') || f.task_name.includes('process_email');
                          return (
                            <tr key={f.id} style={{ borderBottom: '1px solid var(--border)' }}>
                              <td style={{ padding: '10px 14px', color: 'var(--text)' }}>
                                <div style={{ fontWeight: 600 }}>{f.task_name.split('.').pop()}</div>
                                <div style={{ fontSize: '11px', color: 'var(--text-3)' }}>ID: {f.task_id.slice(0, 8)}...</div>
                              </td>
                              <td style={{ padding: '10px 14px', color: 'var(--text-2)' }}>
                                <div style={{ color: '#ef4444', fontWeight: 500 }}>{f.exception_type}</div>
                                <div style={{ fontSize: '11px', color: 'var(--text-3)', maxWidth: '360px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                                  {f.exception_message}
                                </div>
                              </td>
                              <td style={{ padding: '10px 14px', color: 'var(--text-3)', fontSize: '11.5px', whiteSpace: 'nowrap' }}>
                                {f.failed_at ? new Date(f.failed_at).toLocaleTimeString() : 'N/A'}
                              </td>
                              <td style={{ padding: '10px 14px', textAlign: 'right', whiteSpace: 'nowrap' }}>
                                <div style={{ display: 'flex', gap: '6px', justifyContent: 'flex-end' }}>
                                  {canRequeue && (
                                    <button
                                      onClick={() => handleRequeueFailure(f.id)}
                                      disabled={actionInProgress[f.id]}
                                      style={{
                                        display: 'flex',
                                        alignItems: 'center',
                                        gap: '4px',
                                        padding: '4px 8px',
                                        background: 'var(--surface2)',
                                        border: '1px solid var(--border)',
                                        borderRadius: '4px',
                                        color: 'var(--primary)',
                                        fontSize: '11.5px',
                                        cursor: 'pointer'
                                      }}
                                    >
                                      <RotateCcw size={11} />
                                      Requeue
                                    </button>
                                  )}
                                  <button
                                    onClick={() => handleResolveFailure(f.id)}
                                    disabled={actionInProgress[f.id]}
                                    style={{
                                      padding: '4px 8px',
                                      background: 'var(--surface2)',
                                      border: '1px solid var(--border)',
                                      borderRadius: '4px',
                                      color: 'var(--text-2)',
                                      fontSize: '11.5px',
                                      cursor: 'pointer'
                                    }}
                                  >
                                    Resolve
                                  </button>
                                </div>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  )}
                </div>
              </>
            )}
          </div>
        )}
        {/* ── Tab 7: System Monitor (Spec 06 §11) ───────────────────────────── */}
        {activeTab === 'system' && (
          <div>
            <div style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              marginBottom: '20px'
            }}>
              <div>
                <h2 style={{ fontSize: '18px', fontWeight: 700, margin: '0 0 4px 0', color: 'var(--text)' }}>
                  System & Infrastructure Monitor
                </h2>
                <p style={{ fontSize: '13px', color: 'var(--text-3)', margin: 0 }}>
                  Host resource metrics, Docker container states, Celery queue depths, and Google 100-user ledger.
                </p>
              </div>
              <button
                onClick={loadSystemOverview}
                disabled={loadingSystem}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '6px',
                  padding: '7px 12px',
                  background: 'var(--surface2)',
                  border: '1px solid var(--border)',
                  borderRadius: '6px',
                  color: 'var(--text)',
                  fontSize: '12.5px',
                  fontWeight: 600,
                  cursor: 'pointer'
                }}
              >
                <RefreshCw size={14} className={loadingSystem ? 'animate-spin' : ''} />
                Refresh Metrics
              </button>
            </div>

            {loadingSystem ? (
              <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-3)' }}>
                Loading system metrics...
              </div>
            ) : !systemOverview ? (
              <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-3)' }}>
                No system metrics available.
              </div>
            ) : (
              <div>
                {/* 1. Host Resource Metrics Cards */}
                <div style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
                  gap: '14px',
                  marginBottom: '24px'
                }}>
                  {/* RAM */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      RAM USAGE
                    </div>
                    <div style={{
                      fontSize: '22px',
                      fontWeight: 700,
                      color: (systemOverview.host?.system?.memory?.percent || 0) > 85 ? '#ef4444' : 'var(--text)'
                    }}>
                      {systemOverview.host?.system?.memory?.percent || 0}%
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '4px' }}>
                      {systemOverview.host?.system?.memory?.used_mb || 0} / {systemOverview.host?.system?.memory?.total_mb || 0} MB
                    </div>
                  </div>

                  {/* Swap */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      SWAP USAGE
                    </div>
                    <div style={{
                      fontSize: '22px',
                      fontWeight: 700,
                      color: (systemOverview.host?.system?.swap?.percent || 0) > 50 ? '#ef4444' : 'var(--text)'
                    }}>
                      {systemOverview.host?.system?.swap?.percent || 0}%
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '4px' }}>
                      {systemOverview.host?.system?.swap?.used_mb || 0} / {systemOverview.host?.system?.swap?.total_mb || 0} MB
                    </div>
                  </div>

                  {/* Disk */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      DISK STORAGE
                    </div>
                    <div style={{
                      fontSize: '22px',
                      fontWeight: 700,
                      color: (systemOverview.host?.system?.disk?.percent || 0) > 80 ? '#ef4444' : 'var(--text)'
                    }}>
                      {systemOverview.host?.system?.disk?.percent || 0}%
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '4px' }}>
                      {systemOverview.host?.system?.disk?.used_gb || 0} / {systemOverview.host?.system?.disk?.total_gb || 0} GB
                    </div>
                  </div>

                  {/* Last Backup */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      LAST BACKUP
                    </div>
                    <div style={{
                      fontSize: '15px',
                      fontWeight: 700,
                      color: systemOverview.host?.last_backup?.status === 'success' ? '#10b981' : '#ef4444',
                      textTransform: 'capitalize'
                    }}>
                      {systemOverview.host?.last_backup?.status || 'No backup yet'}
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '6px' }}>
                      {systemOverview.host?.last_backup?.timestamp ? new Date(systemOverview.host.last_backup.timestamp).toLocaleString() : '—'}
                    </div>
                  </div>

                  {/* Google 100-User Ledger */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      GOOGLE USER LEDGER
                    </div>
                    <div style={{
                      fontSize: '22px',
                      fontWeight: 700,
                      color: systemOverview.google_ledger?.warning_active ? '#f59e0b' : 'var(--text)'
                    }}>
                      {systemOverview.google_ledger?.connected_count || 0} / 100
                    </div>
                    <div style={{ fontSize: '11.5px', color: systemOverview.google_ledger?.warning_active ? '#f59e0b' : 'var(--text-3)', marginTop: '4px' }}>
                      {systemOverview.google_ledger?.warning_active ? 'Warning: Limit Approaching' : 'Cap: 100 test accounts'}
                    </div>
                  </div>
                </div>

                {/* 2. Operations & Queues Grid */}
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px', marginBottom: '24px' }}>
                  {/* Queues */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '18px'
                  }}>
                    <div style={{ fontSize: '14px', fontWeight: 600, color: 'var(--text)', marginBottom: '14px' }}>
                      Celery Queue Depths
                    </div>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                      {Object.entries(systemOverview.application?.queue_depths || {}).map(([q, depth]) => (
                        <div key={q} style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          padding: '6px 10px',
                          background: 'var(--surface2)',
                          borderRadius: '4px',
                          fontSize: '12.5px'
                        }}>
                          <span style={{ fontWeight: 500, color: 'var(--text)' }}>{q}</span>
                          <span style={{ fontWeight: 600, color: depth > 0 ? 'var(--primary)' : 'var(--text-3)' }}>
                            {depth} tasks
                          </span>
                        </div>
                      ))}
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '12px' }}>
                      Worker Heartbeat: {systemOverview.application?.worker_heartbeat_age_sec !== null ? `${systemOverview.application?.worker_heartbeat_age_sec}s ago` : 'offline'}
                    </div>
                  </div>

                  {/* Application Metrics */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '18px'
                  }}>
                    <div style={{ fontSize: '14px', fontWeight: 600, color: 'var(--text)', marginBottom: '14px' }}>
                      Application Health & Services
                    </div>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 10px', background: 'var(--surface2)', borderRadius: '4px', fontSize: '12.5px' }}>
                        <span style={{ color: 'var(--text)' }}>Open Task Failures (DLQ)</span>
                        <span style={{ fontWeight: 600, color: (systemOverview.application?.open_task_failures || 0) > 0 ? '#ef4444' : '#10b981' }}>
                          {systemOverview.application?.open_task_failures || 0}
                        </span>
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 10px', background: 'var(--surface2)', borderRadius: '4px', fontSize: '12.5px' }}>
                        <span style={{ color: 'var(--text)' }}>Actions Outcome Unknown</span>
                        <span style={{ fontWeight: 600, color: (systemOverview.application?.outcome_unknown_count || 0) > 0 ? '#f59e0b' : 'var(--text-3)' }}>
                          {systemOverview.application?.outcome_unknown_count || 0}
                        </span>
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 10px', background: 'var(--surface2)', borderRadius: '4px', fontSize: '12.5px' }}>
                        <span style={{ color: 'var(--text)' }}>Redis Memory</span>
                        <span style={{ fontWeight: 600, color: 'var(--text)' }}>
                          {systemOverview.application?.redis_memory?.used_human || 'N/A'} / {systemOverview.application?.redis_memory?.max_human || '150M'}
                        </span>
                      </div>
                    </div>
                  </div>
                </div>

                {/* 3. Google 100-User Ledger Table */}
                <div style={{
                  background: 'var(--surface)',
                  border: '1px solid var(--border)',
                  borderRadius: '8px',
                  overflow: 'hidden'
                }}>
                  <div style={{ padding: '14px 18px', borderBottom: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <div style={{ fontSize: '14px', fontWeight: 600, color: 'var(--text)' }}>
                      Connected Google Accounts ({systemOverview.google_ledger?.connected_count || 0} / 100)
                    </div>
                    {systemOverview.google_ledger?.warning_active && (
                      <span style={{ fontSize: '12px', color: '#f59e0b', fontWeight: 600, display: 'flex', alignItems: 'center', gap: '4px' }}>
                        <AlertTriangle size={14} /> Reached 80% of test user limit
                      </span>
                    )}
                  </div>
                  <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12.5px' }}>
                    <thead>
                      <tr style={{ background: 'var(--surface2)', borderBottom: '1px solid var(--border)', textAlign: 'left', color: 'var(--text-3)' }}>
                        <th style={{ padding: '8px 14px' }}>Google Account Email</th>
                        <th style={{ padding: '8px 14px' }}>Google Subject ID</th>
                        <th style={{ padding: '8px 14px' }}>First Connected</th>
                        <th style={{ padding: '8px 14px' }}>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(systemOverview.google_ledger?.accounts || []).map((acc, idx) => (
                        <tr key={idx} style={{ borderBottom: '1px solid var(--border)' }}>
                          <td style={{ padding: '8px 14px', fontWeight: 500, color: 'var(--text)' }}>{acc.email}</td>
                          <td style={{ padding: '8px 14px', fontFamily: 'monospace', color: 'var(--text-3)', fontSize: '11.5px' }}>{acc.google_subject_id}</td>
                          <td style={{ padding: '8px 14px', color: 'var(--text-3)' }}>
                            {acc.created_at ? new Date(acc.created_at).toLocaleDateString() : '—'}
                          </td>
                          <td style={{ padding: '8px 14px' }}>
                            <span style={{ fontSize: '11px', padding: '2px 6px', background: 'var(--surface2)', borderRadius: '4px', textTransform: 'capitalize' }}>
                              {acc.status}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}

        {/* ── Tab 4: AI Usage & Reliability (Spec 03b §8) ───────────────────── */}
        {activeTab === 'ai' && (
          <div>
            <div style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              marginBottom: '20px'
            }}>
              <div>
                <h2 style={{ fontSize: '18px', fontWeight: 600, color: 'var(--text)', margin: 0 }}>
                  AI Usage, Reliability & Breakers
                </h2>
                <p style={{ fontSize: '13px', color: 'var(--text-3)', margin: '4px 0 0 0' }}>
                  Provider health, rate budget token buckets, fallback metrics, and per-organization token consumption.
                </p>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <select
                  value={usageDays}
                  onChange={(e) => {
                    const d = Number(e.target.value);
                    setUsageDays(d);
                    loadLlmUsage(d);
                  }}
                  style={{
                    padding: '6px 10px',
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '6px',
                    color: 'var(--text)',
                    fontSize: '12.5px'
                  }}
                >
                  <option value={1}>Last 24 Hours</option>
                  <option value={7}>Last 7 Days</option>
                  <option value={30}>Last 30 Days</option>
                </select>

                <button
                  onClick={() => loadLlmUsage(usageDays)}
                  disabled={loadingLlmUsage}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: '6px',
                    padding: '7px 12px',
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '6px',
                    color: 'var(--text-2)',
                    fontSize: '12.5px',
                    cursor: 'pointer'
                  }}
                >
                  <RefreshCw size={13} className={loadingLlmUsage ? 'animate-spin' : ''} />
                  Refresh
                </button>
              </div>
            </div>

            {loadingLlmUsage && !llmUsage ? (
              <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-3)' }}>
                Loading AI usage metrics...
              </div>
            ) : !llmUsage ? (
              <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-3)' }}>
                No AI metrics recorded yet.
              </div>
            ) : (
              <>
                {/* Provider Status Grid */}
                <div style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))',
                  gap: '12px',
                  marginBottom: '24px'
                }}>
                  {Object.entries(llmUsage.providers || {}).map(([pName, pInfo]) => (
                    <div key={pName} style={{
                      background: 'var(--surface)',
                      border: '1px solid var(--border)',
                      borderRadius: '8px',
                      padding: '16px'
                    }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
                        <span style={{ fontSize: '14px', fontWeight: 600, color: 'var(--text)', textTransform: 'capitalize' }}>
                          {pName}
                        </span>
                        <span style={{
                          fontSize: '11px',
                          fontWeight: 600,
                          padding: '2px 8px',
                          borderRadius: '4px',
                          background: pInfo.enabled ? 'rgba(34, 197, 94, 0.12)' : 'rgba(239, 68, 68, 0.12)',
                          color: pInfo.enabled ? '#22c55e' : '#ef4444'
                        }}>
                          {pInfo.enabled ? 'Active' : (pInfo.disabled_reason || 'Disabled')}
                        </span>
                      </div>
                      <div style={{ fontSize: '12px', color: 'var(--text-3)', display: 'flex', flexDirection: 'column', gap: '4px' }}>
                        <div>Circuit Breaker: <strong style={{ color: pInfo.breaker_open ? '#ef4444' : 'var(--text-2)' }}>{pInfo.breaker_open ? 'OPEN (Tripped)' : 'Closed (Healthy)'}</strong></div>
                        <div>Current Minute Calls: <strong style={{ color: 'var(--text-2)' }}>{pInfo.current_minute_calls}</strong></div>
                      </div>
                    </div>
                  ))}
                </div>

                {/* Per-Organization Usage Table */}
                <div style={{
                  background: 'var(--surface)',
                  border: '1px solid var(--border)',
                  borderRadius: '8px',
                  overflow: 'hidden',
                  marginBottom: '24px'
                }}>
                  <div style={{ padding: '14px 16px', borderBottom: '1px solid var(--border)' }}>
                    <h3 style={{ fontSize: '14px', fontWeight: 600, margin: 0, color: 'var(--text)' }}>
                      Organization Consumption
                    </h3>
                  </div>

                  <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12.5px' }}>
                    <thead>
                      <tr style={{ background: 'var(--surface2)', borderBottom: '1px solid var(--border)', textAlign: 'left', color: 'var(--text-3)' }}>
                        <th style={{ padding: '10px 14px' }}>Organization</th>
                        <th style={{ padding: '10px 14px' }}>Total Calls</th>
                        <th style={{ padding: '10px 14px' }}>Tokens (In / Out)</th>
                        <th style={{ padding: '10px 14px' }}>Total Tokens</th>
                        <th style={{ padding: '10px 14px' }}>Daily Average</th>
                        <th style={{ padding: '10px 14px' }}>Degraded (Rules)</th>
                        <th style={{ padding: '10px 14px' }}>Latency (p50 / p95)</th>
                        <th style={{ padding: '10px 14px' }}>Last Provider</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(!llmUsage.organizations || llmUsage.organizations.length === 0) ? (
                        <tr>
                          <td colSpan={8} style={{ padding: '24px', textAlign: 'center', color: 'var(--text-3)' }}>
                            No organization usage records found in selected window.
                          </td>
                        </tr>
                      ) : (
                        llmUsage.organizations.map(org => (
                          <tr key={org.organization_id} style={{
                            borderBottom: '1px solid var(--border)',
                            background: org.warn_exceeded ? 'rgba(239, 68, 68, 0.05)' : 'transparent'
                          }}>
                            <td style={{ padding: '10px 14px', fontWeight: 600, color: 'var(--text)' }}>
                              {org.organization_name}
                              {org.warn_exceeded && (
                                <span style={{ marginLeft: '6px', fontSize: '10px', background: '#ef4444', color: '#fff', padding: '1px 5px', borderRadius: '3px' }}>
                                  High Volume
                                </span>
                              )}
                            </td>
                            <td style={{ padding: '10px 14px', color: 'var(--text-2)' }}>{org.total_calls}</td>
                            <td style={{ padding: '10px 14px', color: 'var(--text-3)' }}>
                              {Number(org.total_prompt_tokens).toLocaleString()} / {Number(org.total_completion_tokens).toLocaleString()}
                            </td>
                            <td style={{ padding: '10px 14px', fontWeight: 600, color: 'var(--text)' }}>
                              {Number(org.total_tokens).toLocaleString()}
                            </td>
                            <td style={{ padding: '10px 14px', color: org.warn_exceeded ? '#ef4444' : 'var(--text-2)', fontWeight: org.warn_exceeded ? 600 : 400 }}>
                              {Number(org.daily_token_avg).toLocaleString()} / day
                            </td>
                            <td style={{ padding: '10px 14px', color: org.degraded_count > 0 ? '#f59e0b' : 'var(--text-3)' }}>
                              {org.degraded_count}
                            </td>
                            <td style={{ padding: '10px 14px', color: 'var(--text-3)' }}>
                              {org.p50_latency_ms || 0}ms / {org.p95_latency_ms || 0}ms
                            </td>
                            <td style={{ padding: '10px 14px', textTransform: 'capitalize', color: 'var(--text-2)' }}>
                              {org.last_provider || '—'}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>

                {/* Error Breakdown Table */}
                {llmUsage.errors && llmUsage.errors.length > 0 && (
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    overflow: 'hidden'
                  }}>
                    <div style={{ padding: '14px 16px', borderBottom: '1px solid var(--border)' }}>
                      <h3 style={{ fontSize: '14px', fontWeight: 600, margin: 0, color: 'var(--text)' }}>
                        Provider Failure & Fallback Log
                      </h3>
                    </div>
                    <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12.5px' }}>
                      <thead>
                        <tr style={{ background: 'var(--surface2)', borderBottom: '1px solid var(--border)', textAlign: 'left', color: 'var(--text-3)' }}>
                          <th style={{ padding: '10px 14px' }}>Error Code</th>
                          <th style={{ padding: '10px 14px' }}>Occurrences</th>
                        </tr>
                      </thead>
                      <tbody>
                        {llmUsage.errors.map(err => (
                          <tr key={err.error_code} style={{ borderBottom: '1px solid var(--border)' }}>
                            <td style={{ padding: '10px 14px', fontFamily: 'monospace', color: 'var(--text)' }}>{err.error_code}</td>
                            <td style={{ padding: '10px 14px', color: '#ef4444', fontWeight: 600 }}>{err.count}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </>
            )}
          </div>
        )}

        {/* ── Tab 7: System Monitor (Spec 06 §11) ───────────────────────────── */}
        {activeTab === 'system' && (
          <div>
            <div style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              marginBottom: '20px'
            }}>
              <div>
                <h2 style={{ fontSize: '18px', fontWeight: 700, margin: '0 0 4px 0', color: 'var(--text)' }}>
                  System & Infrastructure Monitor
                </h2>
                <p style={{ fontSize: '13px', color: 'var(--text-3)', margin: 0 }}>
                  Host resource metrics, Docker container states, Celery queue depths, and Google 100-user ledger.
                </p>
              </div>
              <button
                onClick={loadSystemOverview}
                disabled={loadingSystem}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '6px',
                  padding: '7px 12px',
                  background: 'var(--surface2)',
                  border: '1px solid var(--border)',
                  borderRadius: '6px',
                  color: 'var(--text)',
                  fontSize: '12.5px',
                  fontWeight: 600,
                  cursor: 'pointer'
                }}
              >
                <RefreshCw size={14} className={loadingSystem ? 'animate-spin' : ''} />
                Refresh Metrics
              </button>
            </div>

            {loadingSystem ? (
              <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-3)' }}>
                Loading system metrics...
              </div>
            ) : !systemOverview ? (
              <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-3)' }}>
                No system metrics available.
              </div>
            ) : (
              <div>
                {/* 1. Host Resource Metrics Cards */}
                <div style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
                  gap: '14px',
                  marginBottom: '24px'
                }}>
                  {/* RAM */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      RAM USAGE
                    </div>
                    <div style={{
                      fontSize: '22px',
                      fontWeight: 700,
                      color: (systemOverview.host?.system?.memory?.percent || 0) > 85 ? '#ef4444' : 'var(--text)'
                    }}>
                      {systemOverview.host?.system?.memory?.percent || 0}%
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '4px' }}>
                      {systemOverview.host?.system?.memory?.used_mb || 0} / {systemOverview.host?.system?.memory?.total_mb || 0} MB
                    </div>
                  </div>

                  {/* Swap */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      SWAP USAGE
                    </div>
                    <div style={{
                      fontSize: '22px',
                      fontWeight: 700,
                      color: (systemOverview.host?.system?.swap?.percent || 0) > 50 ? '#ef4444' : 'var(--text)'
                    }}>
                      {systemOverview.host?.system?.swap?.percent || 0}%
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '4px' }}>
                      {systemOverview.host?.system?.swap?.used_mb || 0} / {systemOverview.host?.system?.swap?.total_mb || 0} MB
                    </div>
                  </div>

                  {/* Disk */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      DISK STORAGE
                    </div>
                    <div style={{
                      fontSize: '22px',
                      fontWeight: 700,
                      color: (systemOverview.host?.system?.disk?.percent || 0) > 80 ? '#ef4444' : 'var(--text)'
                    }}>
                      {systemOverview.host?.system?.disk?.percent || 0}%
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '4px' }}>
                      {systemOverview.host?.system?.disk?.used_gb || 0} / {systemOverview.host?.system?.disk?.total_gb || 0} GB
                    </div>
                  </div>

                  {/* Last Backup */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      LAST BACKUP
                    </div>
                    <div style={{
                      fontSize: '15px',
                      fontWeight: 700,
                      color: systemOverview.host?.last_backup?.status === 'success' ? '#10b981' : '#ef4444',
                      textTransform: 'capitalize'
                    }}>
                      {systemOverview.host?.last_backup?.status || 'No backup yet'}
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '6px' }}>
                      {systemOverview.host?.last_backup?.timestamp ? new Date(systemOverview.host.last_backup.timestamp).toLocaleString() : '—'}
                    </div>
                  </div>

                  {/* Google 100-User Ledger */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      GOOGLE USER LEDGER
                    </div>
                    <div style={{
                      fontSize: '22px',
                      fontWeight: 700,
                      color: systemOverview.google_ledger?.warning_active ? '#f59e0b' : 'var(--text)'
                    }}>
                      {systemOverview.google_ledger?.connected_count || 0} / 100
                    </div>
                    <div style={{ fontSize: '11.5px', color: systemOverview.google_ledger?.warning_active ? '#f59e0b' : 'var(--text-3)', marginTop: '4px' }}>
                      {systemOverview.google_ledger?.warning_active ? 'Warning: Limit Approaching' : 'Cap: 100 test accounts'}
                    </div>
                  </div>
                </div>

                {/* 2. Operations & Queues Grid */}
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px', marginBottom: '24px' }}>
                  {/* Queues */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '18px'
                  }}>
                    <div style={{ fontSize: '14px', fontWeight: 600, color: 'var(--text)', marginBottom: '14px' }}>
                      Celery Queue Depths
                    </div>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                      {Object.entries(systemOverview.application?.queue_depths || {}).map(([q, depth]) => (
                        <div key={q} style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          padding: '6px 10px',
                          background: 'var(--surface2)',
                          borderRadius: '4px',
                          fontSize: '12.5px'
                        }}>
                          <span style={{ fontWeight: 500, color: 'var(--text)' }}>{q}</span>
                          <span style={{ fontWeight: 600, color: depth > 0 ? 'var(--primary)' : 'var(--text-3)' }}>
                            {depth} tasks
                          </span>
                        </div>
                      ))}
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '12px' }}>
                      Worker Heartbeat: {systemOverview.application?.worker_heartbeat_age_sec !== null ? `${systemOverview.application?.worker_heartbeat_age_sec}s ago` : 'offline'}
                    </div>
                  </div>

                  {/* Application Metrics */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '18px'
                  }}>
                    <div style={{ fontSize: '14px', fontWeight: 600, color: 'var(--text)', marginBottom: '14px' }}>
                      Application Health & Services
                    </div>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 10px', background: 'var(--surface2)', borderRadius: '4px', fontSize: '12.5px' }}>
                        <span style={{ color: 'var(--text)' }}>Open Task Failures (DLQ)</span>
                        <span style={{ fontWeight: 600, color: (systemOverview.application?.open_task_failures || 0) > 0 ? '#ef4444' : '#10b981' }}>
                          {systemOverview.application?.open_task_failures || 0}
                        </span>
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 10px', background: 'var(--surface2)', borderRadius: '4px', fontSize: '12.5px' }}>
                        <span style={{ color: 'var(--text)' }}>Actions Outcome Unknown</span>
                        <span style={{ fontWeight: 600, color: (systemOverview.application?.outcome_unknown_count || 0) > 0 ? '#f59e0b' : 'var(--text-3)' }}>
                          {systemOverview.application?.outcome_unknown_count || 0}
                        </span>
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 10px', background: 'var(--surface2)', borderRadius: '4px', fontSize: '12.5px' }}>
                        <span style={{ color: 'var(--text)' }}>Redis Memory</span>
                        <span style={{ fontWeight: 600, color: 'var(--text)' }}>
                          {systemOverview.application?.redis_memory?.used_human || 'N/A'} / {systemOverview.application?.redis_memory?.max_human || '150M'}
                        </span>
                      </div>
                    </div>
                  </div>
                </div>

                {/* 3. Google 100-User Ledger Table */}
                <div style={{
                  background: 'var(--surface)',
                  border: '1px solid var(--border)',
                  borderRadius: '8px',
                  overflow: 'hidden'
                }}>
                  <div style={{ padding: '14px 18px', borderBottom: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <div style={{ fontSize: '14px', fontWeight: 600, color: 'var(--text)' }}>
                      Connected Google Accounts ({systemOverview.google_ledger?.connected_count || 0} / 100)
                    </div>
                    {systemOverview.google_ledger?.warning_active && (
                      <span style={{ fontSize: '12px', color: '#f59e0b', fontWeight: 600, display: 'flex', alignItems: 'center', gap: '4px' }}>
                        <AlertTriangle size={14} /> Reached 80% of test user limit
                      </span>
                    )}
                  </div>
                  <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12.5px' }}>
                    <thead>
                      <tr style={{ background: 'var(--surface2)', borderBottom: '1px solid var(--border)', textAlign: 'left', color: 'var(--text-3)' }}>
                        <th style={{ padding: '8px 14px' }}>Google Account Email</th>
                        <th style={{ padding: '8px 14px' }}>Google Subject ID</th>
                        <th style={{ padding: '8px 14px' }}>First Connected</th>
                        <th style={{ padding: '8px 14px' }}>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(systemOverview.google_ledger?.accounts || []).map((acc, idx) => (
                        <tr key={idx} style={{ borderBottom: '1px solid var(--border)' }}>
                          <td style={{ padding: '8px 14px', fontWeight: 500, color: 'var(--text)' }}>{acc.email}</td>
                          <td style={{ padding: '8px 14px', fontFamily: 'monospace', color: 'var(--text-3)', fontSize: '11.5px' }}>{acc.google_subject_id}</td>
                          <td style={{ padding: '8px 14px', color: 'var(--text-3)' }}>
                            {acc.created_at ? new Date(acc.created_at).toLocaleDateString() : '—'}
                          </td>
                          <td style={{ padding: '8px 14px' }}>
                            <span style={{ fontSize: '11px', padding: '2px 6px', background: 'var(--surface2)', borderRadius: '4px', textTransform: 'capitalize' }}>
                              {acc.status}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}
        {activeTab === 'context' && (
          <div>
            <div style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              marginBottom: '20px'
            }}>
              <div>
                <h2 style={{ fontSize: '18px', fontWeight: 600, color: 'var(--text)', margin: 0 }}>
                  Context Store & Retrieval
                </h2>
                <p style={{ fontSize: '13px', color: 'var(--text-3)', margin: '4px 0 0 0' }}>
                  Unified context store health, chunk metrics, storage breakdown, and webhook status across organizations.
                </p>
              </div>

              <button
                onClick={loadContextStats}
                disabled={loadingContextStats}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '6px',
                  padding: '7px 14px',
                  background: 'var(--surface)',
                  border: '1px solid var(--border)',
                  borderRadius: '6px',
                  fontSize: '13px',
                  fontWeight: 500,
                  color: 'var(--text)',
                  cursor: 'pointer'
                }}
              >
                <RefreshCw size={14} className={loadingContextStats ? 'animate-spin' : ''} />
                Refresh
              </button>
            </div>

            {loadingContextStats && !contextStats ? (
              <div style={{ textAlign: 'center', padding: '40px', color: 'var(--text-3)' }}>
                Loading context store metrics...
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
                {/* Metric Cards */}
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '14px' }}>
                  <div style={{ border: '1px solid var(--border)', borderRadius: '8px', padding: '16px', background: 'var(--surface)' }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)' }}>Total Documents</div>
                    <div style={{ fontSize: '24px', fontWeight: 600, marginTop: '4px', color: 'var(--text)' }}>
                      {contextStats?.total_documents ?? 0}
                    </div>
                  </div>
                  <div style={{ border: '1px solid var(--border)', borderRadius: '8px', padding: '16px', background: 'var(--surface)' }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)' }}>Total Vector Chunks</div>
                    <div style={{ fontSize: '24px', fontWeight: 600, marginTop: '4px', color: 'var(--text)' }}>
                      {contextStats?.total_chunks ?? 0}
                    </div>
                  </div>
                  <div style={{ border: '1px solid var(--border)', borderRadius: '8px', padding: '16px', background: 'var(--surface)' }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)' }}>Active Sources</div>
                    <div style={{ fontSize: '24px', fontWeight: 600, marginTop: '4px', color: 'var(--text)' }}>
                      {contextStats?.total_sources ?? 0}
                    </div>
                  </div>
                  <div style={{ border: '1px solid var(--border)', borderRadius: '8px', padding: '16px', background: 'var(--surface)' }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)' }}>Webhook Endpoints</div>
                    <div style={{ fontSize: '24px', fontWeight: 600, marginTop: '4px', color: 'var(--text)' }}>
                      {contextStats?.active_webhooks ?? 0}
                    </div>
                  </div>
                </div>

                {/* Storage Breakdown */}
                <div style={{ border: '1px solid var(--border)', borderRadius: '8px', padding: '18px', background: 'var(--surface)' }}>
                  <div style={{ fontWeight: 600, fontSize: '14px', marginBottom: '14px', color: 'var(--text)' }}>
                    Document Storage Breakdown
                  </div>
                  {contextStats?.breakdown && Object.keys(contextStats.breakdown).length > 0 ? (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                      {Object.entries(contextStats.breakdown).map(([source, count]) => (
                        <div key={source} style={{ display: 'flex', justifyContent: 'space-between', fontSize: '13px', borderBottom: '1px solid var(--border)', paddingBottom: '8px' }}>
                          <span style={{ textTransform: 'capitalize', color: 'var(--text-2)', fontWeight: 500 }}>
                            {source}
                          </span>
                          <span style={{ fontWeight: 600, color: 'var(--text)' }}>
                            {count} documents
                          </span>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div style={{ fontSize: '13px', color: 'var(--text-3)' }}>
                      No context documents indexed yet.
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        )}

        {/* ── Tab 7: System Monitor (Spec 06 §11) ───────────────────────────── */}
        {activeTab === 'system' && (
          <div>
            <div style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              marginBottom: '20px'
            }}>
              <div>
                <h2 style={{ fontSize: '18px', fontWeight: 700, margin: '0 0 4px 0', color: 'var(--text)' }}>
                  System & Infrastructure Monitor
                </h2>
                <p style={{ fontSize: '13px', color: 'var(--text-3)', margin: 0 }}>
                  Host resource metrics, Docker container states, Celery queue depths, and Google 100-user ledger.
                </p>
              </div>
              <button
                onClick={loadSystemOverview}
                disabled={loadingSystem}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '6px',
                  padding: '7px 12px',
                  background: 'var(--surface2)',
                  border: '1px solid var(--border)',
                  borderRadius: '6px',
                  color: 'var(--text)',
                  fontSize: '12.5px',
                  fontWeight: 600,
                  cursor: 'pointer'
                }}
              >
                <RefreshCw size={14} className={loadingSystem ? 'animate-spin' : ''} />
                Refresh Metrics
              </button>
            </div>

            {loadingSystem ? (
              <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-3)' }}>
                Loading system metrics...
              </div>
            ) : !systemOverview ? (
              <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-3)' }}>
                No system metrics available.
              </div>
            ) : (
              <div>
                {/* 1. Host Resource Metrics Cards */}
                <div style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
                  gap: '14px',
                  marginBottom: '24px'
                }}>
                  {/* RAM */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      RAM USAGE
                    </div>
                    <div style={{
                      fontSize: '22px',
                      fontWeight: 700,
                      color: (systemOverview.host?.system?.memory?.percent || 0) > 85 ? '#ef4444' : 'var(--text)'
                    }}>
                      {systemOverview.host?.system?.memory?.percent || 0}%
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '4px' }}>
                      {systemOverview.host?.system?.memory?.used_mb || 0} / {systemOverview.host?.system?.memory?.total_mb || 0} MB
                    </div>
                  </div>

                  {/* Swap */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      SWAP USAGE
                    </div>
                    <div style={{
                      fontSize: '22px',
                      fontWeight: 700,
                      color: (systemOverview.host?.system?.swap?.percent || 0) > 50 ? '#ef4444' : 'var(--text)'
                    }}>
                      {systemOverview.host?.system?.swap?.percent || 0}%
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '4px' }}>
                      {systemOverview.host?.system?.swap?.used_mb || 0} / {systemOverview.host?.system?.swap?.total_mb || 0} MB
                    </div>
                  </div>

                  {/* Disk */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      DISK STORAGE
                    </div>
                    <div style={{
                      fontSize: '22px',
                      fontWeight: 700,
                      color: (systemOverview.host?.system?.disk?.percent || 0) > 80 ? '#ef4444' : 'var(--text)'
                    }}>
                      {systemOverview.host?.system?.disk?.percent || 0}%
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '4px' }}>
                      {systemOverview.host?.system?.disk?.used_gb || 0} / {systemOverview.host?.system?.disk?.total_gb || 0} GB
                    </div>
                  </div>

                  {/* Last Backup */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      LAST BACKUP
                    </div>
                    <div style={{
                      fontSize: '15px',
                      fontWeight: 700,
                      color: systemOverview.host?.last_backup?.status === 'success' ? '#10b981' : '#ef4444',
                      textTransform: 'capitalize'
                    }}>
                      {systemOverview.host?.last_backup?.status || 'No backup yet'}
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '6px' }}>
                      {systemOverview.host?.last_backup?.timestamp ? new Date(systemOverview.host.last_backup.timestamp).toLocaleString() : '—'}
                    </div>
                  </div>

                  {/* Google 100-User Ledger */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      GOOGLE USER LEDGER
                    </div>
                    <div style={{
                      fontSize: '22px',
                      fontWeight: 700,
                      color: systemOverview.google_ledger?.warning_active ? '#f59e0b' : 'var(--text)'
                    }}>
                      {systemOverview.google_ledger?.connected_count || 0} / 100
                    </div>
                    <div style={{ fontSize: '11.5px', color: systemOverview.google_ledger?.warning_active ? '#f59e0b' : 'var(--text-3)', marginTop: '4px' }}>
                      {systemOverview.google_ledger?.warning_active ? 'Warning: Limit Approaching' : 'Cap: 100 test accounts'}
                    </div>
                  </div>
                </div>

                {/* 2. Operations & Queues Grid */}
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px', marginBottom: '24px' }}>
                  {/* Queues */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '18px'
                  }}>
                    <div style={{ fontSize: '14px', fontWeight: 600, color: 'var(--text)', marginBottom: '14px' }}>
                      Celery Queue Depths
                    </div>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                      {Object.entries(systemOverview.application?.queue_depths || {}).map(([q, depth]) => (
                        <div key={q} style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          padding: '6px 10px',
                          background: 'var(--surface2)',
                          borderRadius: '4px',
                          fontSize: '12.5px'
                        }}>
                          <span style={{ fontWeight: 500, color: 'var(--text)' }}>{q}</span>
                          <span style={{ fontWeight: 600, color: depth > 0 ? 'var(--primary)' : 'var(--text-3)' }}>
                            {depth} tasks
                          </span>
                        </div>
                      ))}
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '12px' }}>
                      Worker Heartbeat: {systemOverview.application?.worker_heartbeat_age_sec !== null ? `${systemOverview.application?.worker_heartbeat_age_sec}s ago` : 'offline'}
                    </div>
                  </div>

                  {/* Application Metrics */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '18px'
                  }}>
                    <div style={{ fontSize: '14px', fontWeight: 600, color: 'var(--text)', marginBottom: '14px' }}>
                      Application Health & Services
                    </div>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 10px', background: 'var(--surface2)', borderRadius: '4px', fontSize: '12.5px' }}>
                        <span style={{ color: 'var(--text)' }}>Open Task Failures (DLQ)</span>
                        <span style={{ fontWeight: 600, color: (systemOverview.application?.open_task_failures || 0) > 0 ? '#ef4444' : '#10b981' }}>
                          {systemOverview.application?.open_task_failures || 0}
                        </span>
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 10px', background: 'var(--surface2)', borderRadius: '4px', fontSize: '12.5px' }}>
                        <span style={{ color: 'var(--text)' }}>Actions Outcome Unknown</span>
                        <span style={{ fontWeight: 600, color: (systemOverview.application?.outcome_unknown_count || 0) > 0 ? '#f59e0b' : 'var(--text-3)' }}>
                          {systemOverview.application?.outcome_unknown_count || 0}
                        </span>
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 10px', background: 'var(--surface2)', borderRadius: '4px', fontSize: '12.5px' }}>
                        <span style={{ color: 'var(--text)' }}>Redis Memory</span>
                        <span style={{ fontWeight: 600, color: 'var(--text)' }}>
                          {systemOverview.application?.redis_memory?.used_human || 'N/A'} / {systemOverview.application?.redis_memory?.max_human || '150M'}
                        </span>
                      </div>
                    </div>
                  </div>
                </div>

                {/* 3. Google 100-User Ledger Table */}
                <div style={{
                  background: 'var(--surface)',
                  border: '1px solid var(--border)',
                  borderRadius: '8px',
                  overflow: 'hidden'
                }}>
                  <div style={{ padding: '14px 18px', borderBottom: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <div style={{ fontSize: '14px', fontWeight: 600, color: 'var(--text)' }}>
                      Connected Google Accounts ({systemOverview.google_ledger?.connected_count || 0} / 100)
                    </div>
                    {systemOverview.google_ledger?.warning_active && (
                      <span style={{ fontSize: '12px', color: '#f59e0b', fontWeight: 600, display: 'flex', alignItems: 'center', gap: '4px' }}>
                        <AlertTriangle size={14} /> Reached 80% of test user limit
                      </span>
                    )}
                  </div>
                  <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12.5px' }}>
                    <thead>
                      <tr style={{ background: 'var(--surface2)', borderBottom: '1px solid var(--border)', textAlign: 'left', color: 'var(--text-3)' }}>
                        <th style={{ padding: '8px 14px' }}>Google Account Email</th>
                        <th style={{ padding: '8px 14px' }}>Google Subject ID</th>
                        <th style={{ padding: '8px 14px' }}>First Connected</th>
                        <th style={{ padding: '8px 14px' }}>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(systemOverview.google_ledger?.accounts || []).map((acc, idx) => (
                        <tr key={idx} style={{ borderBottom: '1px solid var(--border)' }}>
                          <td style={{ padding: '8px 14px', fontWeight: 500, color: 'var(--text)' }}>{acc.email}</td>
                          <td style={{ padding: '8px 14px', fontFamily: 'monospace', color: 'var(--text-3)', fontSize: '11.5px' }}>{acc.google_subject_id}</td>
                          <td style={{ padding: '8px 14px', color: 'var(--text-3)' }}>
                            {acc.created_at ? new Date(acc.created_at).toLocaleDateString() : '—'}
                          </td>
                          <td style={{ padding: '8px 14px' }}>
                            <span style={{ fontSize: '11px', padding: '2px 6px', background: 'var(--surface2)', borderRadius: '4px', textTransform: 'capitalize' }}>
                              {acc.status}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}
        {activeTab === 'audit' && (
          <div>
            <div style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              marginBottom: '20px'
            }}>
              <div>
                <h2 style={{ fontSize: '18px', fontWeight: 600, color: 'var(--text)', margin: 0 }}>
                  Security & Platform Audit Log
                </h2>
                <p style={{ fontSize: '13px', color: 'var(--text-3)', margin: '4px 0 0 0' }}>
                  Immutable, append-only security log tracking authentications, connection changes, draft executions, and admin actions.
                </p>
              </div>

              <button
                onClick={loadAuditLogs}
                disabled={loadingAudit}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '6px',
                  padding: '7px 14px',
                  background: 'var(--surface)',
                  border: '1px solid var(--border)',
                  borderRadius: '6px',
                  fontSize: '13px',
                  fontWeight: 500,
                  color: 'var(--text)',
                  cursor: 'pointer'
                }}
              >
                <RefreshCw size={14} className={loadingAudit ? 'animate-spin' : ''} />
                Refresh
              </button>
            </div>

            {loadingAudit && auditLogs.length === 0 ? (
              <div style={{ textAlign: 'center', padding: '40px', color: 'var(--text-3)' }}>
                Loading audit trail...
              </div>
            ) : auditLogs.length === 0 ? (
              <div style={{ textAlign: 'center', padding: '40px', color: 'var(--text-3)', border: '1px dashed var(--border)', borderRadius: '8px' }}>
                No audit events recorded yet.
              </div>
            ) : (
              <div style={{ border: '1px solid var(--border)', borderRadius: '8px', overflow: 'hidden', background: 'var(--surface)' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12.5px' }}>
                  <thead>
                    <tr style={{ borderBottom: '1px solid var(--border)', textAlign: 'left', color: 'var(--text-3)', background: 'var(--surface2)' }}>
                      <th style={{ padding: '10px 14px' }}>Timestamp</th>
                      <th style={{ padding: '10px 14px' }}>Actor</th>
                      <th style={{ padding: '10px 14px' }}>Action</th>
                      <th style={{ padding: '10px 14px' }}>Outcome</th>
                      <th style={{ padding: '10px 14px' }}>Target</th>
                      <th style={{ padding: '10px 14px' }}>Metadata</th>
                    </tr>
                  </thead>
                  <tbody>
                    {auditLogs.map((evt) => (
                      <tr key={evt.id} style={{ borderBottom: '1px solid var(--border)' }}>
                        <td style={{ padding: '10px 14px', color: 'var(--text-3)', whiteSpace: 'nowrap' }}>
                          {new Date(evt.created_at).toLocaleString()}
                        </td>
                        <td style={{ padding: '10px 14px', fontWeight: 500, color: 'var(--text-1)' }}>
                          <span style={{ fontSize: '11px', padding: '2px 6px', background: 'var(--surface2)', borderRadius: '4px', textTransform: 'capitalize' }}>
                            {evt.actor_type}
                          </span>
                        </td>
                        <td style={{ padding: '10px 14px', fontWeight: 600, color: 'var(--primary)' }}>
                          {evt.action}
                        </td>
                        <td style={{ padding: '10px 14px' }}>
                          <span style={{
                            fontSize: '11px',
                            padding: '2px 6px',
                            borderRadius: '4px',
                            fontWeight: 600,
                            color: evt.outcome === 'success' ? '#10b981' : '#ef4444',
                            background: evt.outcome === 'success' ? '#10b98115' : '#ef444415'
                          }}>
                            {evt.outcome}
                          </span>
                        </td>
                        <td style={{ padding: '10px 14px', color: 'var(--text-2)' }}>
                          {evt.target_type ? `${evt.target_type}:${evt.target_id || ''}` : '—'}
                        </td>
                        <td style={{ padding: '10px 14px', color: 'var(--text-3)', fontFamily: 'monospace', fontSize: '11px' }}>
                          {JSON.stringify(evt.metadata || {})}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {/* ── Tab 7: System Monitor (Spec 06 §11) ───────────────────────────── */}
        {activeTab === 'system' && (
          <div>
            <div style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              marginBottom: '20px'
            }}>
              <div>
                <h2 style={{ fontSize: '18px', fontWeight: 700, margin: '0 0 4px 0', color: 'var(--text)' }}>
                  System & Infrastructure Monitor
                </h2>
                <p style={{ fontSize: '13px', color: 'var(--text-3)', margin: 0 }}>
                  Host resource metrics, Docker container states, Celery queue depths, and Google 100-user ledger.
                </p>
              </div>
              <button
                onClick={loadSystemOverview}
                disabled={loadingSystem}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '6px',
                  padding: '7px 12px',
                  background: 'var(--surface2)',
                  border: '1px solid var(--border)',
                  borderRadius: '6px',
                  color: 'var(--text)',
                  fontSize: '12.5px',
                  fontWeight: 600,
                  cursor: 'pointer'
                }}
              >
                <RefreshCw size={14} className={loadingSystem ? 'animate-spin' : ''} />
                Refresh Metrics
              </button>
            </div>

            {loadingSystem ? (
              <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-3)' }}>
                Loading system metrics...
              </div>
            ) : !systemOverview ? (
              <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-3)' }}>
                No system metrics available.
              </div>
            ) : (
              <div>
                {/* 1. Host Resource Metrics Cards */}
                <div style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
                  gap: '14px',
                  marginBottom: '24px'
                }}>
                  {/* RAM */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      RAM USAGE
                    </div>
                    <div style={{
                      fontSize: '22px',
                      fontWeight: 700,
                      color: (systemOverview.host?.system?.memory?.percent || 0) > 85 ? '#ef4444' : 'var(--text)'
                    }}>
                      {systemOverview.host?.system?.memory?.percent || 0}%
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '4px' }}>
                      {systemOverview.host?.system?.memory?.used_mb || 0} / {systemOverview.host?.system?.memory?.total_mb || 0} MB
                    </div>
                  </div>

                  {/* Swap */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      SWAP USAGE
                    </div>
                    <div style={{
                      fontSize: '22px',
                      fontWeight: 700,
                      color: (systemOverview.host?.system?.swap?.percent || 0) > 50 ? '#ef4444' : 'var(--text)'
                    }}>
                      {systemOverview.host?.system?.swap?.percent || 0}%
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '4px' }}>
                      {systemOverview.host?.system?.swap?.used_mb || 0} / {systemOverview.host?.system?.swap?.total_mb || 0} MB
                    </div>
                  </div>

                  {/* Disk */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      DISK STORAGE
                    </div>
                    <div style={{
                      fontSize: '22px',
                      fontWeight: 700,
                      color: (systemOverview.host?.system?.disk?.percent || 0) > 80 ? '#ef4444' : 'var(--text)'
                    }}>
                      {systemOverview.host?.system?.disk?.percent || 0}%
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '4px' }}>
                      {systemOverview.host?.system?.disk?.used_gb || 0} / {systemOverview.host?.system?.disk?.total_gb || 0} GB
                    </div>
                  </div>

                  {/* Last Backup */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      LAST BACKUP
                    </div>
                    <div style={{
                      fontSize: '15px',
                      fontWeight: 700,
                      color: systemOverview.host?.last_backup?.status === 'success' ? '#10b981' : '#ef4444',
                      textTransform: 'capitalize'
                    }}>
                      {systemOverview.host?.last_backup?.status || 'No backup yet'}
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '6px' }}>
                      {systemOverview.host?.last_backup?.timestamp ? new Date(systemOverview.host.last_backup.timestamp).toLocaleString() : '—'}
                    </div>
                  </div>

                  {/* Google 100-User Ledger */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '16px'
                  }}>
                    <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 600, marginBottom: '6px' }}>
                      GOOGLE USER LEDGER
                    </div>
                    <div style={{
                      fontSize: '22px',
                      fontWeight: 700,
                      color: systemOverview.google_ledger?.warning_active ? '#f59e0b' : 'var(--text)'
                    }}>
                      {systemOverview.google_ledger?.connected_count || 0} / 100
                    </div>
                    <div style={{ fontSize: '11.5px', color: systemOverview.google_ledger?.warning_active ? '#f59e0b' : 'var(--text-3)', marginTop: '4px' }}>
                      {systemOverview.google_ledger?.warning_active ? 'Warning: Limit Approaching' : 'Cap: 100 test accounts'}
                    </div>
                  </div>
                </div>

                {/* 2. Operations & Queues Grid */}
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px', marginBottom: '24px' }}>
                  {/* Queues */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '18px'
                  }}>
                    <div style={{ fontSize: '14px', fontWeight: 600, color: 'var(--text)', marginBottom: '14px' }}>
                      Celery Queue Depths
                    </div>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                      {Object.entries(systemOverview.application?.queue_depths || {}).map(([q, depth]) => (
                        <div key={q} style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          padding: '6px 10px',
                          background: 'var(--surface2)',
                          borderRadius: '4px',
                          fontSize: '12.5px'
                        }}>
                          <span style={{ fontWeight: 500, color: 'var(--text)' }}>{q}</span>
                          <span style={{ fontWeight: 600, color: depth > 0 ? 'var(--primary)' : 'var(--text-3)' }}>
                            {depth} tasks
                          </span>
                        </div>
                      ))}
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-3)', marginTop: '12px' }}>
                      Worker Heartbeat: {systemOverview.application?.worker_heartbeat_age_sec !== null ? `${systemOverview.application?.worker_heartbeat_age_sec}s ago` : 'offline'}
                    </div>
                  </div>

                  {/* Application Metrics */}
                  <div style={{
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    padding: '18px'
                  }}>
                    <div style={{ fontSize: '14px', fontWeight: 600, color: 'var(--text)', marginBottom: '14px' }}>
                      Application Health & Services
                    </div>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 10px', background: 'var(--surface2)', borderRadius: '4px', fontSize: '12.5px' }}>
                        <span style={{ color: 'var(--text)' }}>Open Task Failures (DLQ)</span>
                        <span style={{ fontWeight: 600, color: (systemOverview.application?.open_task_failures || 0) > 0 ? '#ef4444' : '#10b981' }}>
                          {systemOverview.application?.open_task_failures || 0}
                        </span>
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 10px', background: 'var(--surface2)', borderRadius: '4px', fontSize: '12.5px' }}>
                        <span style={{ color: 'var(--text)' }}>Actions Outcome Unknown</span>
                        <span style={{ fontWeight: 600, color: (systemOverview.application?.outcome_unknown_count || 0) > 0 ? '#f59e0b' : 'var(--text-3)' }}>
                          {systemOverview.application?.outcome_unknown_count || 0}
                        </span>
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 10px', background: 'var(--surface2)', borderRadius: '4px', fontSize: '12.5px' }}>
                        <span style={{ color: 'var(--text)' }}>Redis Memory</span>
                        <span style={{ fontWeight: 600, color: 'var(--text)' }}>
                          {systemOverview.application?.redis_memory?.used_human || 'N/A'} / {systemOverview.application?.redis_memory?.max_human || '150M'}
                        </span>
                      </div>
                    </div>
                  </div>
                </div>

                {/* 3. Google 100-User Ledger Table */}
                <div style={{
                  background: 'var(--surface)',
                  border: '1px solid var(--border)',
                  borderRadius: '8px',
                  overflow: 'hidden'
                }}>
                  <div style={{ padding: '14px 18px', borderBottom: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <div style={{ fontSize: '14px', fontWeight: 600, color: 'var(--text)' }}>
                      Connected Google Accounts ({systemOverview.google_ledger?.connected_count || 0} / 100)
                    </div>
                    {systemOverview.google_ledger?.warning_active && (
                      <span style={{ fontSize: '12px', color: '#f59e0b', fontWeight: 600, display: 'flex', alignItems: 'center', gap: '4px' }}>
                        <AlertTriangle size={14} /> Reached 80% of test user limit
                      </span>
                    )}
                  </div>
                  <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12.5px' }}>
                    <thead>
                      <tr style={{ background: 'var(--surface2)', borderBottom: '1px solid var(--border)', textAlign: 'left', color: 'var(--text-3)' }}>
                        <th style={{ padding: '8px 14px' }}>Google Account Email</th>
                        <th style={{ padding: '8px 14px' }}>Google Subject ID</th>
                        <th style={{ padding: '8px 14px' }}>First Connected</th>
                        <th style={{ padding: '8px 14px' }}>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(systemOverview.google_ledger?.accounts || []).map((acc, idx) => (
                        <tr key={idx} style={{ borderBottom: '1px solid var(--border)' }}>
                          <td style={{ padding: '8px 14px', fontWeight: 500, color: 'var(--text)' }}>{acc.email}</td>
                          <td style={{ padding: '8px 14px', fontFamily: 'monospace', color: 'var(--text-3)', fontSize: '11.5px' }}>{acc.google_subject_id}</td>
                          <td style={{ padding: '8px 14px', color: 'var(--text-3)' }}>
                            {acc.created_at ? new Date(acc.created_at).toLocaleDateString() : '—'}
                          </td>
                          <td style={{ padding: '8px 14px' }}>
                            <span style={{ fontSize: '11px', padding: '2px 6px', background: 'var(--surface2)', borderRadius: '4px', textTransform: 'capitalize' }}>
                              {acc.status}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      {/* ── APPROVE MODAL (Spec 01a §5.1, §5.2, §6.4) ───────────────────────── */}
      {selectedRequest && (
        <div style={{
          position: 'fixed',
          inset: 0,
          background: 'rgba(0, 0, 0, 0.45)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          zIndex: 9999,
          padding: '16px'
        }}>
          <div style={{
            background: 'var(--surface)',
            border: '1px solid var(--border)',
            borderRadius: '8px',
            maxWidth: '520px',
            width: '100%',
            padding: '24px',
            boxShadow: '0 8px 30px rgba(0, 0, 0, 0.15)'
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
              <h3 style={{ fontSize: '16px', fontWeight: 700, margin: 0 }}>
                Approve Signup Request
              </h3>
              <button
                onClick={() => setSelectedRequest(null)}
                style={{ background: 'none', border: 'none', color: 'var(--text-3)', cursor: 'pointer' }}
              >
                <X size={18} />
              </button>
            </div>

            <div style={{
              background: 'var(--surface2)',
              border: '1px solid var(--border)',
              borderRadius: '6px',
              padding: '12px 14px',
              marginBottom: '16px',
              fontSize: '13px'
            }}>
              <div style={{ color: 'var(--text)', fontWeight: 600 }}>{selectedRequest.full_name || 'User'}</div>
              <div style={{ color: 'var(--text-3)', fontSize: '12px' }}>{selectedRequest.email}</div>
            </div>

            <form onSubmit={handleApproveSubmit}>
              {/* Organization Mode */}
              <div style={{ marginBottom: '14px' }}>
                <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: 'var(--text-2)', marginBottom: '6px' }}>
                  Workspace Provisioning
                </label>
                <div style={{ display: 'flex', gap: '8px' }}>
                  <button
                    type="button"
                    onClick={() => {
                      setOrgMode('new');
                      setUserRole('owner');
                    }}
                    style={{
                      flex: 1,
                      padding: '8px 12px',
                      background: orgMode === 'new' ? 'var(--primary-bg)' : 'var(--surface)',
                      border: orgMode === 'new' ? '1px solid var(--primary)' : '1px solid var(--border)',
                      borderRadius: '6px',
                      color: orgMode === 'new' ? 'var(--primary)' : 'var(--text-2)',
                      fontSize: '12.5px',
                      fontWeight: 600,
                      cursor: 'pointer'
                    }}
                  >
                    New Workspace
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setOrgMode('existing');
                      setUserRole('member');
                    }}
                    style={{
                      flex: 1,
                      padding: '8px 12px',
                      background: orgMode === 'existing' ? 'var(--primary-bg)' : 'var(--surface)',
                      border: orgMode === 'existing' ? '1px solid var(--primary)' : '1px solid var(--border)',
                      borderRadius: '6px',
                      color: orgMode === 'existing' ? 'var(--primary)' : 'var(--text-2)',
                      fontSize: '12.5px',
                      fontWeight: 600,
                      cursor: 'pointer'
                    }}
                  >
                    Existing Organization
                  </button>
                </div>
              </div>

              {/* Org Name or Org ID */}
              {orgMode === 'new' ? (
                <div style={{ marginBottom: '14px' }}>
                  <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: 'var(--text-2)', marginBottom: '4px' }}>
                    Workspace Name
                  </label>
                  <input
                    type="text"
                    value={orgName}
                    onChange={(e) => setOrgName(e.target.value)}
                    required
                    style={{
                      width: '100%',
                      padding: '8px 12px',
                      background: 'var(--surface2)',
                      border: '1px solid var(--border)',
                      borderRadius: '6px',
                      fontSize: '13px',
                      color: 'var(--text)'
                    }}
                  />
                </div>
              ) : (
                <div style={{ marginBottom: '14px' }}>
                  <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: 'var(--text-2)', marginBottom: '4px' }}>
                    Organization ID (UUID)
                  </label>
                  <input
                    type="text"
                    value={orgId}
                    onChange={(e) => setOrgId(e.target.value)}
                    placeholder="Enter existing organization UUID"
                    required
                    style={{
                      width: '100%',
                      padding: '8px 12px',
                      background: 'var(--surface2)',
                      border: '1px solid var(--border)',
                      borderRadius: '6px',
                      fontSize: '13px',
                      color: 'var(--text)'
                    }}
                  />
                </div>
              )}

              {/* Role selection */}
              <div style={{ marginBottom: '14px' }}>
                <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: 'var(--text-2)', marginBottom: '4px' }}>
                  Role in Organization
                </label>
                <select
                  value={userRole}
                  onChange={(e) => setUserRole(e.target.value)}
                  style={{
                    width: '100%',
                    padding: '8px 12px',
                    background: 'var(--surface2)',
                    border: '1px solid var(--border)',
                    borderRadius: '6px',
                    fontSize: '13px',
                    color: 'var(--text)'
                  }}
                >
                  <option value="owner">Owner (Full access)</option>
                  <option value="admin">Admin</option>
                  <option value="member">Member</option>
                </select>
              </div>

              {/* Note */}
              <div style={{ marginBottom: '16px' }}>
                <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: 'var(--text-2)', marginBottom: '4px' }}>
                  Decision Note (Optional)
                </label>
                <input
                  type="text"
                  placeholder="e.g. Approved for beta trial"
                  value={approveNote}
                  onChange={(e) => setApproveNote(e.target.value)}
                  style={{
                    width: '100%',
                    padding: '8px 12px',
                    background: 'var(--surface2)',
                    border: '1px solid var(--border)',
                    borderRadius: '6px',
                    fontSize: '13px',
                    color: 'var(--text)'
                  }}
                />
              </div>

              {/* ── GOOGLE TEST-USER ALLOWLIST CHECKBOX (Spec 01a §5.2 & §6.4) ─── */}
              {publishingMode === 'testing' && (
                <div style={{
                  background: 'rgba(217, 119, 6, 0.08)',
                  border: '1px solid rgba(217, 119, 6, 0.25)',
                  borderRadius: '6px',
                  padding: '14px',
                  marginBottom: '20px'
                }}>
                  <div style={{ display: 'flex', alignItems: 'flex-start', gap: '8px', marginBottom: '8px' }}>
                    <AlertTriangle size={16} style={{ color: 'var(--amber)', flexShrink: 0, marginTop: '2px' }} />
                    <div style={{ fontSize: '12.5px', color: 'var(--text)', lineHeight: '1.4' }}>
                      Before approving: add <strong>{selectedRequest.email}</strong> as a test user in Google Cloud Console → Google Auth Platform → Audience → Test users.
                    </div>
                  </div>

                  <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginTop: '10px' }}>
                    <button
                      type="button"
                      onClick={() => copyEmail(selectedRequest.email)}
                      style={{
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: '4px',
                        padding: '5px 10px',
                        background: 'var(--surface)',
                        border: '1px solid var(--border)',
                        borderRadius: '4px',
                        fontSize: '11.5px',
                        color: 'var(--text)',
                        cursor: 'pointer'
                      }}
                    >
                      <Copy size={12} />
                      Copy Email
                    </button>

                    <label style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: '8px',
                      fontSize: '12.5px',
                      color: 'var(--text)',
                      fontWeight: 600,
                      cursor: 'pointer'
                    }}>
                      <input
                        type="checkbox"
                        checked={allowlistConfirmed}
                        onChange={(e) => setAllowlistConfirmed(e.target.checked)}
                        style={{ cursor: 'pointer' }}
                      />
                      I added this email to the Google OAuth test users
                    </label>
                  </div>
                </div>
              )}

              {/* Buttons */}
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px' }}>
                <button
                  type="button"
                  onClick={() => setSelectedRequest(null)}
                  style={{
                    padding: '8px 14px',
                    background: 'transparent',
                    border: '1px solid var(--border)',
                    borderRadius: '6px',
                    fontSize: '13px',
                    color: 'var(--text-2)',
                    cursor: 'pointer'
                  }}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submittingApprove || (publishingMode === 'testing' && !allowlistConfirmed)}
                  style={{
                    padding: '8px 16px',
                    background: 'var(--primary)',
                    color: 'white',
                    border: 'none',
                    borderRadius: '6px',
                    fontSize: '13px',
                    fontWeight: 600,
                    cursor: submittingApprove || (publishingMode === 'testing' && !allowlistConfirmed) ? 'not-allowed' : 'pointer',
                    opacity: submittingApprove || (publishingMode === 'testing' && !allowlistConfirmed) ? 0.6 : 1
                  }}
                >
                  {submittingApprove ? 'Approving...' : 'Confirm Approval'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ── REJECT MODAL ──────────────────────────────────────────────────── */}
      {rejectingRequest && (
        <div style={{
          position: 'fixed',
          inset: 0,
          background: 'rgba(0, 0, 0, 0.45)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          zIndex: 9999,
          padding: '16px'
        }}>
          <div style={{
            background: 'var(--surface)',
            border: '1px solid var(--border)',
            borderRadius: '8px',
            maxWidth: '440px',
            width: '100%',
            padding: '24px',
            boxShadow: '0 8px 30px rgba(0, 0, 0, 0.15)'
          }}>
            <h3 style={{ fontSize: '16px', fontWeight: 700, margin: '0 0 8px' }}>
              Reject Signup Request
            </h3>
            <p style={{ fontSize: '13px', color: 'var(--text-2)', marginBottom: '16px' }}>
              Rejecting <strong>{rejectingRequest.email}</strong> will prevent this user from accessing the system.
            </p>

            <form onSubmit={handleRejectSubmit}>
              <div style={{ marginBottom: '16px' }}>
                <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: 'var(--text-2)', marginBottom: '4px' }}>
                  Rejection Reason (Visible to user)
                </label>
                <input
                  type="text"
                  placeholder="e.g. Not eligible at this time"
                  value={rejectNote}
                  onChange={(e) => setRejectNote(e.target.value)}
                  style={{
                    width: '100%',
                    padding: '8px 12px',
                    background: 'var(--surface2)',
                    border: '1px solid var(--border)',
                    borderRadius: '6px',
                    fontSize: '13px',
                    color: 'var(--text)'
                  }}
                />
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px' }}>
                <button
                  type="button"
                  onClick={() => setRejectingRequest(null)}
                  style={{
                    padding: '8px 14px',
                    background: 'transparent',
                    border: '1px solid var(--border)',
                    borderRadius: '6px',
                    fontSize: '13px',
                    color: 'var(--text-2)',
                    cursor: 'pointer'
                  }}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submittingReject}
                  style={{
                    padding: '8px 16px',
                    background: '#ef4444',
                    color: 'white',
                    border: 'none',
                    borderRadius: '6px',
                    fontSize: '13px',
                    fontWeight: 600,
                    cursor: submittingReject ? 'not-allowed' : 'pointer'
                  }}
                >
                  {submittingReject ? 'Rejecting...' : 'Confirm Rejection'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ── SUSPEND MODAL ─────────────────────────────────────────────────── */}
      {suspendingUser && (
        <div style={{
          position: 'fixed',
          inset: 0,
          background: 'rgba(0, 0, 0, 0.45)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          zIndex: 9999,
          padding: '16px'
        }}>
          <div style={{
            background: 'var(--surface)',
            border: '1px solid var(--border)',
            borderRadius: '8px',
            maxWidth: '440px',
            width: '100%',
            padding: '24px',
            boxShadow: '0 8px 30px rgba(0, 0, 0, 0.15)'
          }}>
            <h3 style={{ fontSize: '16px', fontWeight: 700, margin: '0 0 8px' }}>
              Suspend User Account
            </h3>
            <p style={{ fontSize: '13px', color: 'var(--text-2)', marginBottom: '16px' }}>
              Suspending <strong>{suspendingUser.email}</strong> will immediately revoke all active sessions and block further access.
            </p>

            <form onSubmit={handleSuspendSubmit}>
              <div style={{ marginBottom: '16px' }}>
                <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: 'var(--text-2)', marginBottom: '4px' }}>
                  Suspension Reason
                </label>
                <input
                  type="text"
                  placeholder="e.g. Account security violation"
                  value={suspendReason}
                  onChange={(e) => setSuspendReason(e.target.value)}
                  required
                  style={{
                    width: '100%',
                    padding: '8px 12px',
                    background: 'var(--surface2)',
                    border: '1px solid var(--border)',
                    borderRadius: '6px',
                    fontSize: '13px',
                    color: 'var(--text)'
                  }}
                />
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px' }}>
                <button
                  type="button"
                  onClick={() => setSuspendingUser(null)}
                  style={{
                    padding: '8px 14px',
                    background: 'transparent',
                    border: '1px solid var(--border)',
                    borderRadius: '6px',
                    fontSize: '13px',
                    color: 'var(--text-2)',
                    cursor: 'pointer'
                  }}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submittingSuspend}
                  style={{
                    padding: '8px 16px',
                    background: '#ef4444',
                    color: 'white',
                    border: 'none',
                    borderRadius: '6px',
                    fontSize: '13px',
                    fontWeight: 600,
                    cursor: submittingSuspend ? 'not-allowed' : 'pointer'
                  }}
                >
                  {submittingSuspend ? 'Suspending...' : 'Confirm Suspension'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
