import React from 'react';
import { motion } from 'framer-motion';
import { useNavigate } from 'react-router-dom';
import {
  Inbox, BarChart3, Eye, FolderKanban,
  Settings, Sun, Moon, Edit3, Activity, Shield, Link2, Database
} from 'lucide-react';
import { useTheme } from './ThemeContext';
import { useAuth } from '../contexts/AuthContext';

const NAV = [
  { id: 'inbox',        icon: Inbox,           label: 'Intelligence Feed' },
  { id: 'projects',     icon: FolderKanban,    label: 'Projects & Tasks' },
  { id: 'drafts',       icon: Edit3,           label: 'Draft Hub' },
  { id: 'analytics',    icon: BarChart3,        label: 'Analytics' },
  { id: 'monitor',      icon: Activity,         label: 'Escalation Monitor' },
  { id: 'archive',      icon: Eye,             label: 'Vision Archive' },
  { id: 'connections',  icon: Link2,           label: 'Connections' },
  { id: 'context',      icon: Database,        label: 'Context Memory' },
];

function NavBtn({ id, icon: Icon, label, active, onClick }) {
  return (
    <motion.button
      onClick={() => onClick(id)}
      whileTap={{ scale: 0.96 }}
      className={`nav-btn${active ? ' active' : ''}`}
    >
      <Icon size={15} strokeWidth={active ? 2.2 : 1.8} />
      {label}
    </motion.button>
  );
}

export default function Sidebar({ active, onNav }) {
  const { isDark, toggle } = useTheme();
  const { user } = useAuth();
  const navigate = useNavigate();

  return (
    <div className="sidebar">
      {/* Brand */}
      <div className="sidebar-brand">
        <img src="/logo.png" height={34} width={34} alt="" />
        <div>
          <div style={{ fontWeight: 700, fontSize: 13.5, letterSpacing: '-0.01em' }}>SoMailer</div>
          <div style={{ fontSize: 11, color: 'var(--text-3)' }}>AI Email Brain</div>
        </div>
      </div>

      {/* Main nav */}
      <nav className="sidebar-nav">
        <div className="nav-section">Workspace</div>
        {NAV.map(item => (
          <NavBtn key={item.id} {...item} active={active === item.id} onClick={onNav} />
        ))}

        {/* Superadmin Console Link (Spec 01a §6.4) */}
        {user?.is_superadmin && (
          <>
            <div className="nav-section" style={{ marginTop: '16px' }}>Platform</div>
            <button
              onClick={() => navigate('/admin')}
              className="nav-btn"
              style={{
                color: 'var(--primary)',
                fontWeight: 600
              }}
            >
              <Shield size={15} strokeWidth={2} />
              Admin Console
            </button>
          </>
        )}
      </nav>

      {/* Footer */}
      <div className="sidebar-foot">
        <NavBtn id="settings" icon={Settings} label="Settings" active={active === 'settings'} onClick={onNav} />
        <button
          onClick={toggle}
          className="nav-btn"
          style={{ marginTop: 2 }}
        >
          {isDark ? <Sun size={15} strokeWidth={1.8} /> : <Moon size={15} strokeWidth={1.8} />}
          {isDark ? 'Light Mode' : 'Dark Mode'}
        </button>
      </div>
    </div>
  );
}
