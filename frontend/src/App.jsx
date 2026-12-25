import React, { useEffect, useRef, useState } from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import axios from 'axios';
import { Search, Bell } from 'lucide-react';

import { ThemeProvider } from './components/ThemeContext';
import { AuthProvider, useAuth } from './contexts/AuthContext';
import ProtectedRoute, { SuperadminRoute } from './components/ProtectedRoute';
import AutomatedEmailHome from './components/AutomatedEmailHome';
import Login from './components/Login';
import PendingApproval from './components/PendingApproval';
import Suspended from './components/Suspended';
import AdminConsole from './components/AdminConsole';
import Sidebar       from './components/Sidebar';
import IntelligenceFeed from './components/IntelligenceFeed';
import AssistantWidget  from './components/AssistantWidget';
import VisionArchive    from './components/VisionArchive_Enhanced';
import Analytics        from './components/Analytics';
import PersonalSpace    from './components/PersonalSpace';
import Drafts           from './components/Drafts';
import EscalationMonitor from './components/EscalationMonitor';
import ConnectionsPage   from './components/ConnectionsPage';
import ContextMemory     from './components/ContextMemory';
import Projects          from './components/Projects';
import Privacy           from './components/Privacy';
import Terms             from './components/Terms';
import DemoSandbox       from './components/DemoSandbox';

/* ── Live status badge ─────────────────────────────────── */
function SystemStatus() {
  const [online, setOnline] = useState(null);

  const ping = async () => {
    try {
      // Use a health check endpoint that doesn't require auth
      await axios.get(`${import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'}/`, { timeout: 2000 });
      setOnline(true);
    } catch {
      setOnline(false);
    }
  };

  useEffect(() => {
    ping();
    const id = setInterval(ping, 8000);
    return () => clearInterval(id);
  }, []);

  if (online === null) return null;
  const cls = online ? 'online' : 'offline';

  return (
    // <div className={`status-badge ${cls}`}>
      <div className={`status-dot ${cls}`} />
    // </div>
  );
}

/* ── Placeholder page ──────────────────────────────────── */
const Placeholder = ({ title }) => (
  <motion.div
    initial={{ opacity:0, y:8 }}
    animate={{ opacity:1, y:0 }}
    style={{ padding:'32px 26px' }}
  >
    <div style={{ fontSize:15, fontWeight:700 }}>{title}</div>
    <div style={{ color:'var(--text-3)', marginTop:6, fontSize:13 }}>
      Phase 3 module — integration pending.
    </div>
  </motion.div>
);

/* ── Profile Dropdown ─────────────────────────────────────── */
function ProfileDropdown({ user, onLogout }) {
  const [isOpen, setIsOpen] = useState(false);
  const dropdownRef = useRef(null);

  useEffect(() => {
    const handleClickOutside = (event) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target)) {
        setIsOpen(false);
      }
    };

    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const userInitial = user?.full_name?.charAt(0) || user?.email?.charAt(0) || 'U';

  return (
    <div ref={dropdownRef} style={{ position: 'relative' }}>
      <button
        onClick={() => setIsOpen(!isOpen)}
        style={{
          width: 36,
          height: 36,
          borderRadius: '50%',
          background: 'var(--primary)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          color: 'white',
          fontSize: 14,
          fontWeight: 700,
          border: 'none',
          cursor: 'pointer',
          transition: 'transform 0.2s'
        }}
        onMouseEnter={(e) => e.target.style.transform = 'scale(1.05)'}
        onMouseLeave={(e) => e.target.style.transform = 'scale(1)'}
      >
        {userInitial}
      </button>

      {isOpen && (
        <motion.div
          initial={{ opacity: 0, y: -10 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -10 }}
          style={{
            position: 'absolute',
            top: 'calc(100% + 8px)',
            right: 0,
            background: 'var(--bg-secondary)',
            border: '1px solid var(--border)',
            borderRadius: '8px',
            padding: '8px 0',
            minWidth: '200px',
            boxShadow: '0 4px 16px rgba(0, 0, 0, 0.1)',
            zIndex: 1000
          }}
        >
          <div style={{ padding: '12px 16px', borderBottom: '1px solid var(--border)' }}>
            <div style={{ fontSize: 14, fontWeight: 600, color: 'var(--text-1)' }}>
              {user?.full_name || 'User'}
            </div>
            <div style={{ fontSize: 12, color: 'var(--text-3)', marginTop: 2 }}>
              {user?.email}
            </div>
            <div style={{ fontSize: 11, color: 'var(--text-3)', marginTop: 4, textTransform: 'uppercase' }}>
              {user?.role}
            </div>
          </div>

          <button
            onClick={onLogout}
            style={{
              width: '100%',
              padding: '10px 16px',
              border: 'none',
              background: 'none',
              textAlign: 'left',
              fontSize: 13,
              color: 'var(--text-2)',
              cursor: 'pointer',
              display: 'flex',
              alignItems: 'center',
              gap: 8
            }}
            onMouseEnter={(e) => e.target.style.background = 'var(--bg-hover)'}
            onMouseLeave={(e) => e.target.style.background = 'none'}
          >
            <span>Sign out</span>
          </button>
        </motion.div>
      )}
    </div>
  );
}

/* ── App shell ─────────────────────────────────────────── */
function Shell({ initialTab = 'inbox' }) {
  const [tab, setTab]        = useState(initialTab);
  const [search, setSearch]  = useState('');
  const { user, logout } = useAuth();

  return (
    <div className="layout">
      <Sidebar active={tab} onNav={setTab} />

      <div className="main">
        {/* Topbar */}
        <div className="topbar">
          <div className="search-wrap">
            <Search size={13} color="var(--text-3)" className="search-icon" />
            <input
              className="search-input"
              placeholder='Search emails, classifications…'
              value={search}
              onChange={e => setSearch(e.target.value)}
            />
          </div>

          <div style={{ marginLeft:'auto', display:'flex', alignItems:'center', gap:12 }}>
            <SystemStatus />
            <button style={{ border:'none', background:'none', cursor:'pointer', color:'var(--text-3)', display:'flex' }}>
              <Bell size={17} strokeWidth={1.8} />
            </button>
            <ProfileDropdown user={user} onLogout={logout} />
          </div>
        </div>

        {/* Page */}
        <div className="page-body">
          <AnimatePresence mode="wait">
            <div key={tab}>
              {tab === 'inbox'       && <IntelligenceFeed />}
              {tab === 'projects'    && <Projects />}
              {tab === 'analytics'   && <Analytics />}
              {tab === 'drafts'      && <Drafts />}
              {tab === 'monitor'     && <EscalationMonitor />}
              {tab === 'archive'     && <VisionArchive />}
              {tab === 'connections' && <ConnectionsPage />}
              {tab === 'context'     && <ContextMemory />}
              {tab === 'settings'    && <PersonalSpace />}
            </div>
          </AnimatePresence>
        </div>
      </div>

      <AssistantWidget pageContext={tab} />
    </div>
  );
}

import { Toaster } from 'react-hot-toast';

export default function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <Toaster position="top-right" />
        <Router>
          <Routes>
            <Route path="/" element={<AutomatedEmailHome />} />
            <Route path="/login" element={<Login />} />
            <Route path="/pending-approval" element={<PendingApproval />} />
            <Route path="/suspended" element={<Suspended />} />
            <Route path="/privacy" element={<Privacy />} />
            <Route path="/terms" element={<Terms />} />
        <Route path="/demo" element={<DemoSandbox />} />
            <Route path="/admin" element={
              <SuperadminRoute>
                <AdminConsole />
              </SuperadminRoute>
            } />
            <Route path="/settings/connections" element={
              <ProtectedRoute>
                <Shell initialTab="connections" />
              </ProtectedRoute>
            } />
            <Route path="/context" element={
              <ProtectedRoute>
                <Shell initialTab="context" />
              </ProtectedRoute>
            } />
            <Route path="/projects" element={
              <ProtectedRoute>
                <Shell initialTab="projects" />
              </ProtectedRoute>
            } />
            <Route path="/dashboard/*" element={
              <ProtectedRoute>
                <Shell />
              </ProtectedRoute>
            } />
            <Route path="*" element={<Navigate to="/" />} />
          </Routes>
        </Router>
      </AuthProvider>
    </ThemeProvider>
  );
}
