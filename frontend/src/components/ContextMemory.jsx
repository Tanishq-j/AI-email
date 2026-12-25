import React, { useState, useEffect } from 'react';
import axios from 'axios';
import { useAuth } from '../contexts/AuthContext';
import {
  Database, FileText, RefreshCw, Trash2, Search,
  UploadCloud, AlertCircle, CheckCircle2, Shield, Info, ExternalLink
} from 'lucide-react';
import toast from 'react-hot-toast';

export default function ContextMemory() {
  const { apiBase, user } = useAuth();
  const [activeTab, setActiveTab] = useState('sources'); // 'sources' | 'activity' | 'preview'
  const [loading, setLoading] = useState(false);

  // Sources & Settings
  const [sources, setSources] = useState([]);
  const [gmailEnabled, setGmailEnabled] = useState(false);
  const [togglingGmail, setTogglingGmail] = useState(false);
  const [purgingGmail, setPurgingGmail] = useState(false);
  const [showPurgeModal, setShowPurgeModal] = useState(false);

  // Documents
  const [documents, setDocuments] = useState([]);
  const [uploading, setUploading] = useState(false);
  const [uploadFile, setUploadFile] = useState(null);

  // Activity / Stats
  const [activityStats, setActivityStats] = useState(null);
  const [webhooks, setWebhooks] = useState([]);

  // Preview Search
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState(null);
  const [searching, setSearching] = useState(false);

  useEffect(() => {
    loadSources();
    loadGmailSetting();
    loadDocuments();
    if (activeTab === 'activity') {
      loadActivity();
    }
  }, [activeTab]);

  const loadSources = async () => {
    try {
      const res = await axios.get(`${apiBase}/api/v1/context/sources`);
      setSources(res.data || []);
    } catch (err) {
      console.error('Failed to load sources', err);
    }
  };

  const loadGmailSetting = async () => {
    try {
      const res = await axios.get(`${apiBase}/api/v1/context/settings/gmail`);
      setGmailEnabled(res.data?.gmail_context_enabled || false);
    } catch (err) {
      console.error('Failed to load gmail setting', err);
    }
  };

  const toggleGmailSetting = async () => {
    setTogglingGmail(true);
    try {
      const res = await axios.put(`${apiBase}/api/v1/context/settings/gmail`, {
        enabled: !gmailEnabled
      });
      setGmailEnabled(res.data?.gmail_context_enabled || false);
      toast.success(`Gmail context ${!gmailEnabled ? 'enabled' : 'disabled'}`);
    } catch (err) {
      toast.error('Failed to update Gmail context setting');
    } finally {
      setTogglingGmail(false);
    }
  };

  const purgePrivateGmail = async () => {
    setPurgingGmail(true);
    try {
      await axios.delete(`${apiBase}/api/v1/context/settings/gmail/purge`);
      toast.success('Private Gmail context purged');
      setShowPurgeModal(false);
      loadDocuments();
    } catch (err) {
      toast.error('Failed to purge private context');
    } finally {
      setPurgingGmail(false);
    }
  };

  const loadDocuments = async () => {
    try {
      const res = await axios.get(`${apiBase}/api/v1/context/documents`);
      setDocuments(res.data || []);
    } catch (err) {
      console.error('Failed to load documents', err);
    }
  };

  const handleFileUpload = async (e) => {
    const file = e.target.files?.[0] || uploadFile;
    if (!file) return;

    if (file.size > 5 * 1024 * 1024) {
      toast.error('File size exceeds 5 MB limit');
      return;
    }

    const formData = new FormData();
    formData.append('file', file);

    setUploading(true);
    const toastId = toast.loading('Indexing document...');
    try {
      await axios.post(`${apiBase}/api/v1/context/documents/upload`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' }
      });
      toast.success('Document indexed successfully', { id: toastId });
      setUploadFile(null);
      loadDocuments();
      loadSources();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to index document', { id: toastId });
    } finally {
      setUploading(false);
    }
  };

  const deleteDocument = async (docId) => {
    if (!window.confirm('Are you sure you want to delete this document from the context store?')) return;
    try {
      await axios.delete(`${apiBase}/api/v1/context/documents/${docId}`);
      toast.success('Document deleted');
      setDocuments(prev => prev.filter(d => d.id !== docId));
    } catch (err) {
      toast.error('Failed to delete document');
    }
  };

  const loadActivity = async () => {
    setLoading(true);
    try {
      const res = await axios.get(`${apiBase}/api/v1/admin/context`);
      setActivityStats(res.data || {});
    } catch (err) {
      console.error('Failed to load activity stats', err);
    } finally {
      setLoading(false);
    }
  };

  const runPreviewSearch = async (e) => {
    e.preventDefault();
    if (!searchQuery.trim()) return;
    setSearching(true);
    try {
      const res = await axios.post(`${apiBase}/api/v1/context/search`, {
        query: searchQuery,
        limit: 5
      });
      setSearchResults(res.data || []);
    } catch (err) {
      toast.error('Search preview failed');
    } finally {
      setSearching(false);
    }
  };

  return (
    <div style={{ padding: '24px 28px', maxWidth: '1100px', margin: '0 auto' }}>
      {/* Top Header */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '20px' }}>
        <div>
          <h1 style={{ fontSize: '20px', fontWeight: 600, margin: 0, color: 'var(--text-1)' }}>
            Context Memory
          </h1>
          <p style={{ fontSize: '13px', color: 'var(--text-3)', margin: '4px 0 0 0' }}>
            Unified context store across Gmail, Slack, Jira, and uploaded documentation. Encrypted at rest.
          </p>
        </div>
      </div>

      {/* Tabs */}
      <div style={{ display: 'flex', gap: '8px', borderBottom: '1px solid var(--border)', marginBottom: '20px' }}>
        <button
          onClick={() => setActiveTab('sources')}
          style={{
            padding: '8px 16px',
            fontSize: '13px',
            fontWeight: activeTab === 'sources' ? 600 : 400,
            color: activeTab === 'sources' ? 'var(--primary)' : 'var(--text-2)',
            borderBottom: activeTab === 'sources' ? '2px solid var(--primary)' : '2px solid transparent',
            background: 'none',
            borderTop: 'none',
            borderLeft: 'none',
            borderRight: 'none',
            cursor: 'pointer'
          }}
        >
          Sources & Settings
        </button>
        <button
          onClick={() => setActiveTab('activity')}
          style={{
            padding: '8px 16px',
            fontSize: '13px',
            fontWeight: activeTab === 'activity' ? 600 : 400,
            color: activeTab === 'activity' ? 'var(--primary)' : 'var(--text-2)',
            borderBottom: activeTab === 'activity' ? '2px solid var(--primary)' : '2px solid transparent',
            background: 'none',
            borderTop: 'none',
            borderLeft: 'none',
            borderRight: 'none',
            cursor: 'pointer'
          }}
        >
          Activity & Health
        </button>
        <button
          onClick={() => setActiveTab('preview')}
          style={{
            padding: '8px 16px',
            fontSize: '13px',
            fontWeight: activeTab === 'preview' ? 600 : 400,
            color: activeTab === 'preview' ? 'var(--primary)' : 'var(--text-2)',
            borderBottom: activeTab === 'preview' ? '2px solid var(--primary)' : '2px solid transparent',
            background: 'none',
            borderTop: 'none',
            borderLeft: 'none',
            borderRight: 'none',
            cursor: 'pointer'
          }}
        >
          Preview Retrieval
        </button>
      </div>

      {/* TAB 1: SOURCES & SETTINGS */}
      {activeTab === 'sources' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
          {/* Gmail Setting */}
          <div style={{ border: '1px solid var(--border)', borderRadius: '8px', padding: '18px', background: 'var(--surface)' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                  <span style={{ fontWeight: 600, fontSize: '14px', color: 'var(--text-1)' }}>Gmail Historical Context</span>
                  <span style={{ fontSize: '11px', padding: '2px 6px', background: 'var(--surface2)', borderRadius: '4px', color: 'var(--text-3)' }}>Private to You</span>
                </div>
                <p style={{ fontSize: '12.5px', color: 'var(--text-3)', margin: '4px 0 0 0' }}>
                  Index your sent/received email history to help AI draft contextual replies. Strictly isolated to your mailbox with 30-day automatic retention.
                </p>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
                <button
                  onClick={toggleGmailSetting}
                  disabled={togglingGmail}
                  style={{
                    padding: '6px 14px',
                    borderRadius: '6px',
                    fontSize: '12.5px',
                    fontWeight: 500,
                    cursor: 'pointer',
                    background: gmailEnabled ? 'var(--surface2)' : 'var(--primary)',
                    color: gmailEnabled ? 'var(--text-1)' : '#ffffff',
                    border: '1px solid var(--border)'
                  }}
                >
                  {gmailEnabled ? 'Disable' : 'Enable'}
                </button>
                {gmailEnabled && (
                  <button
                    onClick={() => setShowPurgeModal(true)}
                    style={{
                      padding: '6px 12px',
                      borderRadius: '6px',
                      fontSize: '12px',
                      color: '#ef4444',
                      background: 'none',
                      border: '1px solid #ef444440',
                      cursor: 'pointer'
                    }}
                  >
                    Purge Context
                  </button>
                )}
              </div>
            </div>
          </div>

          {/* Slack Integration Card */}
          <div style={{ border: '1px solid var(--border)', borderRadius: '8px', padding: '18px', background: 'var(--surface)' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                  <span style={{ fontWeight: 600, fontSize: '14px', color: 'var(--text-1)' }}>Slack Ingestion</span>
                  <span style={{ fontSize: '11px', padding: '2px 6px', background: 'var(--surface2)', borderRadius: '4px', color: 'var(--text-3)' }}>Ephemeral Mode</span>
                </div>
                <p style={{ fontSize: '12.5px', color: 'var(--text-3)', margin: '4px 0 0 0' }}>
                  Default transient mode: recent messages (last 15) are fetched ephemerally into worker memory cache during reply generation. Slack messages are never stored at rest.
                </p>
              </div>
            </div>
          </div>

          {/* Jira Integration Card */}
          <div style={{ border: '1px solid var(--border)', borderRadius: '8px', padding: '18px', background: 'var(--surface)' }}>
            <div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <span style={{ fontWeight: 600, fontSize: '14px', color: 'var(--text-1)' }}>Jira Issue Context</span>
                <span style={{ fontSize: '11px', padding: '2px 6px', background: 'var(--surface2)', borderRadius: '4px', color: 'var(--text-3)' }}>30-day retention</span>
              </div>
              <p style={{ fontSize: '12.5px', color: 'var(--text-3)', margin: '4px 0 0 0' }}>
                Issues and resolution summaries are indexed via dynamic webhooks. Jira keys (e.g., PROJ-123) mentioned in incoming emails receive high-relevance link boosting.
              </p>
            </div>
          </div>

          {/* Document Upload & Knowledge */}
          <div style={{ border: '1px solid var(--border)', borderRadius: '8px', padding: '18px', background: 'var(--surface)' }}>
            <div style={{ marginBottom: '16px' }}>
              <span style={{ fontWeight: 600, fontSize: '14px', color: 'var(--text-1)' }}>Uploaded Documentation</span>
              <p style={{ fontSize: '12.5px', color: 'var(--text-3)', margin: '4px 0 0 0' }}>
                Upload SOPs, product documentation, and FAQs (.txt, .md, .pdf, .docx up to 5 MB, 100 pages). Documents are split into semantic chunks and encrypted at rest.
              </p>
            </div>

            {/* Upload form */}
            <div style={{ display: 'flex', gap: '12px', alignItems: 'center', marginBottom: '16px' }}>
              <input
                type="file"
                accept=".txt,.md,.pdf,.docx"
                onChange={handleFileUpload}
                disabled={uploading}
                style={{ fontSize: '12.5px', color: 'var(--text-2)' }}
              />
              {uploading && <span style={{ fontSize: '12px', color: 'var(--text-3)' }}>Processing & embedding...</span>}
            </div>

            {/* Documents Table */}
            {documents.length === 0 ? (
              <div style={{ padding: '24px', textAlign: 'center', color: 'var(--text-3)', fontSize: '13px', border: '1px dashed var(--border)', borderRadius: '6px' }}>
                No custom documents uploaded yet.
              </div>
            ) : (
              <div style={{ overflowX: 'auto' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12.5px' }}>
                  <thead>
                    <tr style={{ borderBottom: '1px solid var(--border)', textAlign: 'left', color: 'var(--text-3)' }}>
                      <th style={{ padding: '8px 12px' }}>Title</th>
                      <th style={{ padding: '8px 12px' }}>Source</th>
                      <th style={{ padding: '8px 12px' }}>Chunks</th>
                      <th style={{ padding: '8px 12px' }}>Size</th>
                      <th style={{ padding: '8px 12px' }}>Indexed</th>
                      <th style={{ padding: '8px 12px', textAlign: 'right' }}>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {documents.map((doc) => (
                      <tr key={doc.id} style={{ borderBottom: '1px solid var(--border)' }}>
                        <td style={{ padding: '10px 12px', fontWeight: 500, color: 'var(--text-1)' }}>{doc.title}</td>
                        <td style={{ padding: '10px 12px', color: 'var(--text-2)' }}>{doc.source_type}</td>
                        <td style={{ padding: '10px 12px', color: 'var(--text-2)' }}>{doc.chunk_count}</td>
                        <td style={{ padding: '10px 12px', color: 'var(--text-3)' }}>{doc.byte_size ? `${(doc.byte_size / 1024).toFixed(1)} KB` : '—'}</td>
                        <td style={{ padding: '10px 12px', color: 'var(--text-3)' }}>{new Date(doc.created_at).toLocaleDateString()}</td>
                        <td style={{ padding: '10px 12px', textAlign: 'right' }}>
                          <button
                            onClick={() => deleteDocument(doc.id)}
                            style={{
                              border: 'none',
                              background: 'none',
                              cursor: 'pointer',
                              color: 'var(--text-3)',
                              padding: '4px'
                            }}
                            title="Delete document"
                          >
                            <Trash2 size={14} />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 2: ACTIVITY & HEALTH */}
      {activeTab === 'activity' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
          {loading ? (
            <div style={{ padding: '30px', textAlign: 'center', color: 'var(--text-3)' }}>Loading context metrics...</div>
          ) : (
            <>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '14px' }}>
                <div style={{ border: '1px solid var(--border)', borderRadius: '8px', padding: '16px', background: 'var(--surface)' }}>
                  <div style={{ fontSize: '12px', color: 'var(--text-3)' }}>Total Documents</div>
                  <div style={{ fontSize: '22px', fontWeight: 600, marginTop: '4px', color: 'var(--text-1)' }}>
                    {activityStats?.total_documents ?? 0}
                  </div>
                </div>
                <div style={{ border: '1px solid var(--border)', borderRadius: '8px', padding: '16px', background: 'var(--surface)' }}>
                  <div style={{ fontSize: '12px', color: 'var(--text-3)' }}>Total Chunks Stored</div>
                  <div style={{ fontSize: '22px', fontWeight: 600, marginTop: '4px', color: 'var(--text-1)' }}>
                    {activityStats?.total_chunks ?? 0}
                  </div>
                </div>
                <div style={{ border: '1px solid var(--border)', borderRadius: '8px', padding: '16px', background: 'var(--surface)' }}>
                  <div style={{ fontSize: '12px', color: 'var(--text-3)' }}>Active Sources</div>
                  <div style={{ fontSize: '22px', fontWeight: 600, marginTop: '4px', color: 'var(--text-1)' }}>
                    {activityStats?.total_sources ?? 0}
                  </div>
                </div>
                <div style={{ border: '1px solid var(--border)', borderRadius: '8px', padding: '16px', background: 'var(--surface)' }}>
                  <div style={{ fontSize: '12px', color: 'var(--text-3)' }}>Events Dropped (Rate limit)</div>
                  <div style={{ fontSize: '22px', fontWeight: 600, marginTop: '4px', color: 'var(--text-1)' }}>
                    {activityStats?.dropped_events ?? 0}
                  </div>
                </div>
              </div>

              {/* By Source Breakdown */}
              <div style={{ border: '1px solid var(--border)', borderRadius: '8px', padding: '18px', background: 'var(--surface)' }}>
                <div style={{ fontWeight: 600, fontSize: '14px', marginBottom: '12px', color: 'var(--text-1)' }}>
                  Storage Breakdown by Source
                </div>
                {activityStats?.breakdown ? (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                    {Object.entries(activityStats.breakdown).map(([source, count]) => (
                      <div key={source} style={{ display: 'flex', justifyContent: 'space-between', fontSize: '13px', borderBottom: '1px solid var(--border)', paddingBottom: '6px' }}>
                        <span style={{ textTransform: 'capitalize', color: 'var(--text-2)' }}>{source}</span>
                        <span style={{ fontWeight: 500, color: 'var(--text-1)' }}>{count} documents</span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div style={{ color: 'var(--text-3)', fontSize: '13px' }}>No documents stored yet.</div>
                )}
              </div>
            </>
          )}
        </div>
      )}

      {/* TAB 3: PREVIEW RETRIEVAL */}
      {activeTab === 'preview' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '18px' }}>
          <div style={{ border: '1px solid var(--border)', borderRadius: '8px', padding: '18px', background: 'var(--surface)' }}>
            <div style={{ fontWeight: 600, fontSize: '14px', marginBottom: '6px', color: 'var(--text-1)' }}>
              Test Semantic Context Retrieval
            </div>
            <p style={{ fontSize: '12.5px', color: 'var(--text-3)', margin: '0 0 14px 0' }}>
              Simulates researcher retrieval using dense vector similarity (`all-MiniLM-L6-v2`), recency decay, and link boosting.
            </p>

            <form onSubmit={runPreviewSearch} style={{ display: 'flex', gap: '8px' }}>
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Enter query (e.g., 'refund policy' or 'PROJ-101')"
                style={{
                  flex: 1,
                  padding: '8px 12px',
                  borderRadius: '6px',
                  border: '1px solid var(--border)',
                  background: 'var(--bg)',
                  color: 'var(--text-1)',
                  fontSize: '13px'
                }}
              />
              <button
                type="submit"
                disabled={searching}
                style={{
                  padding: '8px 16px',
                  borderRadius: '6px',
                  background: 'var(--primary)',
                  color: '#ffffff',
                  border: 'none',
                  fontSize: '13px',
                  fontWeight: 500,
                  cursor: 'pointer'
                }}
              >
                {searching ? 'Searching...' : 'Search'}
              </button>
            </form>
          </div>

          {searchResults && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
              <div style={{ fontSize: '12px', color: 'var(--text-3)', fontWeight: 500 }}>
                {searchResults.length} matches found
              </div>
              {searchResults.length === 0 ? (
                <div style={{ padding: '24px', textAlign: 'center', color: 'var(--text-3)', fontSize: '13px', border: '1px dashed var(--border)', borderRadius: '6px' }}>
                  No matching context chunks found for this query.
                </div>
              ) : (
                searchResults.map((item, idx) => (
                  <div key={idx} style={{ border: '1px solid var(--border)', borderRadius: '8px', padding: '14px', background: 'var(--surface)' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                        <span style={{ fontSize: '11px', padding: '2px 6px', background: 'var(--surface2)', borderRadius: '4px', textTransform: 'uppercase', fontWeight: 600, color: 'var(--text-2)' }}>
                          {item.source_type}
                        </span>
                        <span style={{ fontSize: '13px', fontWeight: 500, color: 'var(--text-1)' }}>
                          {item.title || 'Untitled Document'}
                        </span>
                      </div>
                      <div style={{ fontSize: '11.5px', color: 'var(--text-3)' }}>
                        Score: {(item.score || 0).toFixed(3)}
                      </div>
                    </div>
                    <div style={{ fontSize: '12.5px', color: 'var(--text-2)', lineHeight: 1.5, whiteSpace: 'pre-wrap', background: 'var(--bg)', padding: '10px', borderRadius: '6px' }}>
                      {item.snippet}
                    </div>
                  </div>
                ))
              )}
            </div>
          )}
        </div>
      )}

      {/* Confirmation Modal for Gmail Purge */}
      {showPurgeModal && (
        <div style={{
          position: 'fixed',
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          backgroundColor: 'rgba(0,0,0,0.5)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          zIndex: 1000
        }}>
          <div style={{
            background: 'var(--surface)',
            border: '1px solid var(--border)',
            borderRadius: '8px',
            padding: '24px',
            maxWidth: '440px',
            width: '90%'
          }}>
            <h3 style={{ fontSize: '16px', fontWeight: 600, margin: '0 0 10px 0', color: 'var(--text-1)' }}>
              Purge Private Gmail Context?
            </h3>
            <p style={{ fontSize: '13px', color: 'var(--text-2)', lineHeight: 1.5, margin: '0 0 20px 0' }}>
              This will permanently delete all indexed Gmail chunks and document records belonging to your personal mailbox. This action cannot be undone.
            </p>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px' }}>
              <button
                onClick={() => setShowPurgeModal(false)}
                style={{
                  padding: '7px 14px',
                  borderRadius: '6px',
                  border: '1px solid var(--border)',
                  background: 'none',
                  fontSize: '12.5px',
                  color: 'var(--text-2)',
                  cursor: 'pointer'
                }}
              >
                Cancel
              </button>
              <button
                onClick={purgePrivateGmail}
                disabled={purgingGmail}
                style={{
                  padding: '7px 14px',
                  borderRadius: '6px',
                  border: 'none',
                  background: '#ef4444',
                  fontSize: '12.5px',
                  color: '#ffffff',
                  fontWeight: 500,
                  cursor: 'pointer'
                }}
              >
                {purgingGmail ? 'Purging...' : 'Confirm Purge'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
