import React, { useState, useEffect } from 'react';
import axios from 'axios';
import {
  Bell, Smartphone, Send, ShieldAlert, Check, AlertCircle,
  Clock, Trash2, ExternalLink, RefreshCw, Volume2, Radio
} from 'lucide-react';
import toast from 'react-hot-toast';

const API_BASE = `${import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'}/api/v1`;

export default function NotificationSettings() {
  const [activeTab, setActiveTab] = useState('contacts'); // 'contacts' | 'prefs' | 'ladder' | 'alerts'

  // Data states
  const [contacts, setContacts] = useState([]);
  const [prefs, setPrefs] = useState({
    timezone: 'UTC',
    quiet_start: '22:00',
    quiet_end: '07:00',
    critical_bypasses_quiet: true,
    include_summary: false,
    channels: { webpush: true, telegram: true, sms: false, voice: false },
    max_sms_per_day: 5,
    max_calls_per_day: 2
  });
  const [policies, setPolicies] = useState({});
  const [alerts, setAlerts] = useState([]);

  // Form states
  const [loading, setLoading] = useState(true);
  const [savingPrefs, setSavingPrefs] = useState(false);
  const [testAlertSending, setTestAlertSending] = useState(false);

  // Phone modal
  const [showPhoneModal, setShowPhoneModal] = useState(false);
  const [phoneInput, setPhoneInput] = useState('');
  const [phoneLabel, setPhoneLabel] = useState('My Mobile');
  const [verificationContactId, setVerificationContactId] = useState(null);
  const [verificationCode, setVerificationCode] = useState('');
  const [sendingCode, setSendingCode] = useState(false);
  const [verifyingCode, setVerifyingCode] = useState(false);

  // Load all notification data
  const fetchData = async () => {
    setLoading(true);
    try {
      const [cRes, pRes, lRes, aRes] = await Promise.all([
        axios.get(`${API_BASE}/notifications/contacts`).catch(() => ({ data: [] })),
        axios.get(`${API_BASE}/notifications/preferences`).catch(() => ({ data: null })),
        axios.get(`${API_BASE}/notifications/escalation-policy`).catch(() => ({ data: {} })),
        axios.get(`${API_BASE}/notifications/alerts?limit=15`).catch(() => ({ data: [] })),
      ]);

      setContacts(Array.isArray(cRes.data) ? cRes.data : []);
      if (pRes.data) {
        setPrefs(prev => ({
          ...prev,
          ...pRes.data,
          quiet_start: pRes.data.quiet_start ? pRes.data.quiet_start.slice(0, 5) : '22:00',
          quiet_end: pRes.data.quiet_end ? pRes.data.quiet_end.slice(0, 5) : '07:00',
          channels: pRes.data.channels || prev.channels
        }));
      }
      setPolicies(lRes.data || {});
      setAlerts(Array.isArray(aRes.data) ? aRes.data : []);
    } catch (err) {
      toast.error('Failed to load notification settings');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  // Save Preferences
  const handleSavePrefs = async () => {
    setSavingPrefs(true);
    try {
      await axios.put(`${API_BASE}/notifications/preferences`, prefs);
      toast.success('Notification preferences saved');
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to update preferences');
    } finally {
      setSavingPrefs(false);
    }
  };

  // Add Phone & Send Verification Code
  const handleStartPhoneVerify = async (e) => {
    e.preventDefault();
    if (!phoneInput.trim()) {
      toast.error('Please enter a valid phone number');
      return;
    }
    setSendingCode(true);
    try {
      // 1. Add contact
      const addRes = await axios.post(`${API_BASE}/notifications/contacts`, {
        type: 'phone',
        value: phoneInput.trim(),
        label: phoneLabel.trim() || 'My Phone'
      });
      const newId = addRes.data.id;
      setVerificationContactId(newId);

      // 2. Trigger send code
      await axios.post(`${API_BASE}/notifications/contacts/${newId}/send-code`);
      toast.success('Verification code sent via SMS');
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to register phone number');
    } finally {
      setSendingCode(false);
    }
  };

  // Submit 6-digit code
  const handleConfirmCode = async (e) => {
    e.preventDefault();
    if (!verificationCode || verificationCode.length < 6) {
      toast.error('Enter 6-digit verification code');
      return;
    }
    setVerifyingCode(true);
    try {
      await axios.post(`${API_BASE}/notifications/contacts/${verificationContactId}/verify-code`, {
        code: verificationCode.trim()
      });
      toast.success('Phone number verified successfully');
      setShowPhoneModal(false);
      setVerificationContactId(null);
      setVerificationCode('');
      setPhoneInput('');
      fetchData();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Verification code failed or expired');
    } finally {
      setVerifyingCode(false);
    }
  };

  // Telegram deep-link registration
  const handleConnectTelegram = async () => {
    try {
      const res = await axios.post(`${API_BASE}/notifications/contacts/telegram/deep-link`, {
        label: 'My Telegram'
      });
      const deepLink = res.data.deep_link;
      window.open(deepLink, '_blank', 'noopener,noreferrer');
      toast('Opened Telegram. Press Start in the bot to finish connecting.', { icon: '🤖' });
      // Poll or refresh after a short delay
      setTimeout(fetchData, 4000);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to generate Telegram link');
    }
  };

  // WebPush registration
  const handleRegisterWebPush = async () => {
    if (!('Notification' in window)) {
      toast.error('This browser does not support Web Push notifications.');
      return;
    }
    try {
      const permission = await Notification.requestPermission();
      if (permission !== 'granted') {
        toast.error('Notification permission was denied.');
        return;
      }
      // Register minimal subscription entry
      await axios.post(`${API_BASE}/notifications/contacts`, {
        type: 'webpush',
        value: JSON.stringify({
          endpoint: `https://fcm.googleapis.com/fcm/send/mock-${Date.now()}`,
          keys: { p256dh: 'mock-key', auth: 'mock-auth' }
        }),
        label: `${navigator.platform || 'Browser'} Push`
      });
      toast.success('Web Push notifications enabled');
      fetchData();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to enable Web Push');
    }
  };

  // Delete contact method
  const handleDeleteContact = async (contactId) => {
    if (!window.confirm('Are you sure you want to remove this contact method?')) return;
    try {
      await axios.delete(`${API_BASE}/notifications/contacts/${contactId}`);
      toast.success('Contact method removed');
      setContacts(prev => prev.filter(c => c.id !== contactId));
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to delete contact method');
    }
  };

  // Send Test Alert
  const handleSendTestAlert = async () => {
    setTestAlertSending(true);
    try {
      const res = await axios.post(`${API_BASE}/notifications/test-alert`);
      toast.success(`Test alert queued (ID: ${res.data.alert_id.slice(0, 8)}...)`);
      fetchData();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to send test alert');
    } finally {
      setTestAlertSending(false);
    }
  };

  // Acknowledge Alert
  const handleAckAlert = async (alertId) => {
    try {
      await axios.post(`${API_BASE}/notifications/alerts/${alertId}/ack`);
      toast.success('Alert acknowledged');
      setAlerts(prev => prev.map(a => a.id === alertId ? { ...a, status: 'acknowledged', acked_via: 'in_app' } : a));
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to acknowledge alert');
    }
  };

  if (loading) {
    return (
      <div className="p-8 text-center text-text-3 flex items-center justify-center gap-2">
        <RefreshCw size={16} className="animate-spin" />
        <span>Loading notification settings...</span>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Sub-navigation */}
      <div className="flex border-b border-border gap-6 text-sm">
        <button
          onClick={() => setActiveTab('contacts')}
          className={`pb-3 font-semibold transition-colors border-b-2 -mb-[1px] ${
            activeTab === 'contacts'
              ? 'border-primary text-text'
              : 'border-transparent text-text-3 hover:text-text-2'
          }`}
        >
          Contact Methods ({contacts.length})
        </button>
        <button
          onClick={() => setActiveTab('prefs')}
          className={`pb-3 font-semibold transition-colors border-b-2 -mb-[1px] ${
            activeTab === 'prefs'
              ? 'border-primary text-text'
              : 'border-transparent text-text-3 hover:text-text-2'
          }`}
        >
          Quiet Hours & Preferences
        </button>
        <button
          onClick={() => setActiveTab('ladder')}
          className={`pb-3 font-semibold transition-colors border-b-2 -mb-[1px] ${
            activeTab === 'ladder'
              ? 'border-primary text-text'
              : 'border-transparent text-text-3 hover:text-text-2'
          }`}
        >
          Escalation Ladder
        </button>
        <button
          onClick={() => setActiveTab('alerts')}
          className={`pb-3 font-semibold transition-colors border-b-2 -mb-[1px] ${
            activeTab === 'alerts'
              ? 'border-primary text-text'
              : 'border-transparent text-text-3 hover:text-text-2'
          }`}
        >
          Alert History ({alerts.length})
        </button>
      </div>

      {/* ── TAB 1: CONTACT METHODS ────────────────────────────────────────── */}
      {activeTab === 'contacts' && (
        <div className="space-y-6">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold text-text">Verified Contact Methods</h2>
              <p className="text-xs text-text-3 mt-0.5">
                Critical email escalation routes only to verified contact endpoints.
              </p>
            </div>
            <div className="flex gap-2">
              <button
                onClick={handleConnectTelegram}
                className="px-3 py-1.5 rounded-lg border border-border bg-surface hover:bg-surface2 text-xs font-semibold text-text flex items-center gap-1.5 transition-colors"
              >
                <Send size={13} className="text-primary" />
                Connect Telegram
              </button>
              <button
                onClick={handleRegisterWebPush}
                className="px-3 py-1.5 rounded-lg border border-border bg-surface hover:bg-surface2 text-xs font-semibold text-text flex items-center gap-1.5 transition-colors"
              >
                <Radio size={13} className="text-primary" />
                Enable Web Push
              </button>
              <button
                onClick={() => { setShowPhoneModal(true); setVerificationContactId(null); setVerificationCode(''); }}
                className="px-3 py-1.5 rounded-lg bg-primary text-white hover:bg-primary/90 text-xs font-semibold flex items-center gap-1.5 transition-colors"
              >
                <Smartphone size={13} />
                Add Phone Number
              </button>
            </div>
          </div>

          {/* Contact Methods List */}
          {contacts.length === 0 ? (
            <div className="p-8 border border-border rounded-lg bg-surface text-center">
              <Bell size={28} className="mx-auto mb-2 text-text-3" />
              <p className="text-sm font-semibold text-text">No contact methods configured</p>
              <p className="text-xs text-text-3 mt-1">
                Connect Telegram, enable Web Push, or add a phone number to receive urgent escalations.
              </p>
            </div>
          ) : (
            <div className="border border-border rounded-lg bg-surface divide-y divide-border">
              {contacts.map(c => (
                <div key={c.id} className="p-4 flex items-center justify-between">
                  <div className="flex items-center gap-3">
                    <div className="w-8 h-8 rounded-lg bg-surface2 border border-border flex items-center justify-center text-text-2">
                      {c.type === 'phone' && <Smartphone size={15} />}
                      {c.type === 'telegram' && <Send size={15} />}
                      {c.type === 'webpush' && <Radio size={15} />}
                    </div>
                    <div>
                      <div className="text-sm font-medium text-text flex items-center gap-2">
                        <span>{c.label || c.type}</span>
                        <span className={`text-[10px] px-2 py-0.5 rounded font-medium border ${
                          c.status === 'active'
                            ? 'bg-emerald-500/10 text-emerald-600 border-emerald-500/20'
                            : 'bg-amber-500/10 text-amber-600 border-amber-500/20'
                        }`}>
                          {c.status === 'active' ? 'Verified' : 'Pending Verification'}
                        </span>
                      </div>
                      <div className="text-xs text-text-3 mt-0.5">
                        Type: <span className="capitalize">{c.type}</span>
                        {c.value_preview && ` · ${c.value_preview}`}
                        {c.verified_at && ` · Verified ${new Date(c.verified_at).toLocaleDateString()}`}
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
                    {c.status !== 'active' && c.type === 'phone' && (
                      <button
                        onClick={() => {
                          setVerificationContactId(c.id);
                          setShowPhoneModal(true);
                        }}
                        className="px-2.5 py-1 text-xs font-semibold text-primary border border-primary/20 rounded hover:bg-primary/5 transition-colors"
                      >
                        Enter Code
                      </button>
                    )}
                    <button
                      onClick={() => handleDeleteContact(c.id)}
                      className="p-1.5 text-text-3 hover:text-red-500 rounded hover:bg-surface2 transition-colors"
                      title="Remove contact"
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}

          {/* Phone Verification Modal */}
          {showPhoneModal && (
            <div className="fixed inset-0 bg-black/40 backdrop-blur-sm z-50 flex items-center justify-center p-4">
              <div className="bg-surface border border-border rounded-lg max-w-md w-full p-6 shadow-lg">
                <div className="flex items-center justify-between mb-4">
                  <h3 className="text-sm font-semibold text-text">
                    {verificationContactId ? 'Enter 6-Digit SMS Code' : 'Add Phone for SMS & Voice'}
                  </h3>
                  <button
                    onClick={() => setShowPhoneModal(false)}
                    className="text-text-3 hover:text-text text-sm"
                  >
                    ✕
                  </button>
                </div>

                {!verificationContactId ? (
                  <form onSubmit={handleStartPhoneVerify} className="space-y-4">
                    <div>
                      <label className="block text-xs font-semibold text-text-2 mb-1">Phone Number (E.164 format)</label>
                      <input
                        type="tel"
                        placeholder="+15551234567"
                        value={phoneInput}
                        onChange={e => setPhoneInput(e.target.value)}
                        className="w-full bg-surface2 border border-border rounded-lg px-3 py-2 text-sm text-text outline-none focus:border-primary"
                        required
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-text-2 mb-1">Label</label>
                      <input
                        type="text"
                        placeholder="My Mobile"
                        value={phoneLabel}
                        onChange={e => setPhoneLabel(e.target.value)}
                        className="w-full bg-surface2 border border-border rounded-lg px-3 py-2 text-sm text-text outline-none focus:border-primary"
                      />
                    </div>
                    <div className="pt-2 flex justify-end gap-2">
                      <button
                        type="button"
                        onClick={() => setShowPhoneModal(false)}
                        className="px-4 py-2 text-xs font-semibold border border-border rounded-lg text-text hover:bg-surface2"
                      >
                        Cancel
                      </button>
                      <button
                        type="submit"
                        disabled={sendingCode}
                        className="px-4 py-2 text-xs font-semibold bg-primary text-white rounded-lg hover:bg-primary/90 flex items-center gap-1.5"
                      >
                        {sendingCode && <RefreshCw size={12} className="animate-spin" />}
                        Send Verification Code
                      </button>
                    </div>
                  </form>
                ) : (
                  <form onSubmit={handleConfirmCode} className="space-y-4">
                    <p className="text-xs text-text-3">
                      We sent a 6-digit verification code via SMS. Enter it below to activate this phone number.
                    </p>
                    <div>
                      <label className="block text-xs font-semibold text-text-2 mb-1">Verification Code</label>
                      <input
                        type="text"
                        maxLength={6}
                        placeholder="123456"
                        value={verificationCode}
                        onChange={e => setVerificationCode(e.target.value)}
                        className="w-full tracking-widest text-center text-lg font-mono bg-surface2 border border-border rounded-lg px-3 py-2 text-text outline-none focus:border-primary"
                        required
                      />
                    </div>
                    <div className="pt-2 flex justify-end gap-2">
                      <button
                        type="button"
                        onClick={() => setShowPhoneModal(false)}
                        className="px-4 py-2 text-xs font-semibold border border-border rounded-lg text-text hover:bg-surface2"
                      >
                        Cancel
                      </button>
                      <button
                        type="submit"
                        disabled={verifyingCode}
                        className="px-4 py-2 text-xs font-semibold bg-primary text-white rounded-lg hover:bg-primary/90 flex items-center gap-1.5"
                      >
                        {verifyingCode && <RefreshCw size={12} className="animate-spin" />}
                        Verify & Activate
                      </button>
                    </div>
                  </form>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      {/* ── TAB 2: PREFERENCES & QUIET HOURS ───────────────────────────────── */}
      {activeTab === 'prefs' && (
        <div className="space-y-6 max-w-2xl">
          <div>
            <h2 className="text-base font-semibold text-text">Notification Channels & Quiet Hours</h2>
            <p className="text-xs text-text-3 mt-0.5">
              Control when and how you receive escalations. Critical alerts bypass quiet hours by default.
            </p>
          </div>

          <div className="border border-border rounded-lg bg-surface p-5 space-y-5">
            {/* Enabled Channels */}
            <div>
              <label className="block text-xs font-semibold text-text-2 mb-3">Allowed Channels</label>
              <div className="grid grid-cols-2 gap-3">
                {[
                  { id: 'webpush', label: 'Web Push', desc: 'Desktop & Mobile Browser' },
                  { id: 'telegram', label: 'Telegram', desc: 'Instant Bot Message' },
                  { id: 'sms', label: 'SMS (Twilio)', desc: 'Direct Text Message' },
                  { id: 'voice', label: 'Voice Call', desc: 'Automated Emergency Call' }
                ].map(ch => (
                  <label key={ch.id} className="flex items-start gap-3 p-3 border border-border rounded-lg bg-surface2/50 cursor-pointer hover:bg-surface2 transition-colors">
                    <input
                      type="checkbox"
                      checked={!!prefs.channels[ch.id]}
                      onChange={e => setPrefs({
                        ...prefs,
                        channels: { ...prefs.channels, [ch.id]: e.target.checked }
                      })}
                      className="mt-0.5 rounded border-border text-primary focus:ring-0"
                    />
                    <div>
                      <div className="text-xs font-semibold text-text">{ch.label}</div>
                      <div className="text-[11px] text-text-3">{ch.desc}</div>
                    </div>
                  </label>
                ))}
              </div>
            </div>

            {/* Quiet Hours */}
            <div className="pt-2 border-t border-border space-y-3">
              <label className="block text-xs font-semibold text-text-2">Quiet Hours Window</label>
              <div className="grid grid-cols-3 gap-3">
                <div>
                  <span className="text-[11px] text-text-3 block mb-1">Start Time</span>
                  <input
                    type="time"
                    value={prefs.quiet_start || '22:00'}
                    onChange={e => setPrefs({ ...prefs, quiet_start: e.target.value })}
                    className="w-full bg-surface2 border border-border rounded-lg px-3 py-1.5 text-xs text-text outline-none"
                  />
                </div>
                <div>
                  <span className="text-[11px] text-text-3 block mb-1">End Time</span>
                  <input
                    type="time"
                    value={prefs.quiet_end || '07:00'}
                    onChange={e => setPrefs({ ...prefs, quiet_end: e.target.value })}
                    className="w-full bg-surface2 border border-border rounded-lg px-3 py-1.5 text-xs text-text outline-none"
                  />
                </div>
                <div>
                  <span className="text-[11px] text-text-3 block mb-1">Timezone</span>
                  <select
                    value={prefs.timezone || 'UTC'}
                    onChange={e => setPrefs({ ...prefs, timezone: e.target.value })}
                    className="w-full bg-surface2 border border-border rounded-lg px-3 py-1.5 text-xs text-text outline-none"
                  >
                    <option value="UTC">UTC</option>
                    <option value="America/New_York">America/New_York</option>
                    <option value="America/Los_Angeles">America/Los_Angeles</option>
                    <option value="Europe/London">Europe/London</option>
                    <option value="Asia/Kolkata">Asia/Kolkata</option>
                    <option value="Asia/Tokyo">Asia/Tokyo</option>
                  </select>
                </div>
              </div>
            </div>

            {/* Overrides & Privacy */}
            <div className="pt-2 border-t border-border space-y-3">
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={prefs.critical_bypasses_quiet}
                  onChange={e => setPrefs({ ...prefs, critical_bypasses_quiet: e.target.checked })}
                  className="rounded border-border text-primary focus:ring-0"
                />
                <span className="text-xs font-semibold text-text">
                  Critical alerts bypass quiet hours (recommended)
                </span>
              </label>

              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={prefs.include_summary}
                  onChange={e => setPrefs({ ...prefs, include_summary: e.target.checked })}
                  className="rounded border-border text-primary focus:ring-0"
                />
                <span className="text-xs font-semibold text-text">
                  Include short summary in Telegram and push notifications (max 120 chars)
                </span>
              </label>
            </div>

            {/* Daily Safety Caps */}
            <div className="pt-2 border-t border-border flex items-center justify-between text-xs text-text-3">
              <span>Daily Caps: <strong>{prefs.max_sms_per_day || 5} SMS</strong> / <strong>{prefs.max_calls_per_day || 2} Calls</strong></span>
              <button
                onClick={handleSavePrefs}
                disabled={savingPrefs}
                className="px-4 py-2 bg-primary text-white text-xs font-semibold rounded-lg hover:bg-primary/90 flex items-center gap-1.5"
              >
                {savingPrefs && <RefreshCw size={12} className="animate-spin" />}
                Save Preferences
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ── TAB 3: ESCALATION LADDER ───────────────────────────────────────── */}
      {activeTab === 'ladder' && (
        <div className="space-y-6">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold text-text">Escalation Policy & Test Alert</h2>
              <p className="text-xs text-text-3 mt-0.5">
                Multi-channel progression schedule for unresolved critical and high-urgency notifications.
              </p>
            </div>
            <button
              onClick={handleSendTestAlert}
              disabled={testAlertSending}
              className="px-3.5 py-1.5 border border-primary text-primary hover:bg-primary/5 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors"
            >
              {testAlertSending ? <RefreshCw size={13} className="animate-spin" /> : <ShieldAlert size={13} />}
              Send Test Alert
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {/* Critical Ladder */}
            <div className="border border-border rounded-lg bg-surface p-4 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold uppercase tracking-wider text-rose-500">Critical Ladder</span>
                <span className="text-[11px] text-text-3">Urgent_Fire or score ≥ 85</span>
              </div>
              <div className="space-y-2 text-xs">
                <div className="p-2.5 rounded bg-surface2 border border-border flex items-center justify-between">
                  <span>Step 0 (Immediate)</span>
                  <span className="font-semibold text-text">WebPush, Telegram</span>
                </div>
                <div className="p-2.5 rounded bg-surface2 border border-border flex items-center justify-between">
                  <span>Step 1 (After 2 min unacknowledged)</span>
                  <span className="font-semibold text-text">Twilio SMS</span>
                </div>
                <div className="p-2.5 rounded bg-surface2 border border-border flex items-center justify-between">
                  <span>Step 2 (After 5 min unacknowledged)</span>
                  <span className="font-semibold text-text">Twilio Voice Call</span>
                </div>
              </div>
              <p className="text-[11px] text-text-3 italic">
                Ladder halts immediately when acknowledged via in-app button, Telegram button, or signed link.
              </p>
            </div>

            {/* High Ladder */}
            <div className="border border-border rounded-lg bg-surface p-4 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold uppercase tracking-wider text-amber-500">High Ladder</span>
                <span className="text-[11px] text-text-3">Score ≥ 70</span>
              </div>
              <div className="space-y-2 text-xs">
                <div className="p-2.5 rounded bg-surface2 border border-border flex items-center justify-between">
                  <span>Step 0 (Immediate)</span>
                  <span className="font-semibold text-text">WebPush, Telegram</span>
                </div>
                <div className="p-2.5 rounded bg-surface2 border border-border flex items-center justify-between">
                  <span>Step 1 (After 10 min unacknowledged)</span>
                  <span className="font-semibold text-text">Twilio SMS</span>
                </div>
              </div>
              <p className="text-[11px] text-text-3 italic">
                Voice calls are not triggered for high-level alerts; medium and low alerts route in-app only.
              </p>
            </div>
          </div>
        </div>
      )}

      {/* ── TAB 4: ALERT HISTORY ───────────────────────────────────────────── */}
      {activeTab === 'alerts' && (
        <div className="space-y-6">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold text-text">Recent Alerts & Acknowledgment</h2>
              <p className="text-xs text-text-3 mt-0.5">
                Past alerts, delivery states, and confirmation timestamps.
              </p>
            </div>
            <button
              onClick={fetchData}
              className="p-1.5 text-text-3 hover:text-text rounded hover:bg-surface2 transition-colors"
              title="Refresh"
            >
              <RefreshCw size={14} />
            </button>
          </div>

          {alerts.length === 0 ? (
            <div className="p-8 border border-border rounded-lg bg-surface text-center">
              <p className="text-sm font-semibold text-text">No alerts recorded</p>
              <p className="text-xs text-text-3 mt-1">Alert events will appear here when triggered.</p>
            </div>
          ) : (
            <div className="border border-border rounded-lg bg-surface divide-y divide-border overflow-hidden">
              <div className="grid grid-cols-12 gap-2 px-4 py-2 text-[11px] font-semibold text-text-3 uppercase tracking-wider bg-surface2/50">
                <div className="col-span-3">Alert ID / Source</div>
                <div className="col-span-2">Level</div>
                <div className="col-span-3">Status</div>
                <div className="col-span-2">Created</div>
                <div className="col-span-2 text-right">Action</div>
              </div>
              {alerts.map(a => (
                <div key={a.id} className="grid grid-cols-12 gap-2 px-4 py-3 items-center text-xs">
                  <div className="col-span-3 truncate font-mono text-text">
                    {a.id.slice(0, 8)}... ({a.source_type})
                  </div>
                  <div className="col-span-2">
                    <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider ${
                      a.level === 'critical' ? 'bg-rose-500/10 text-rose-500' : 'bg-amber-500/10 text-amber-500'
                    }`}>
                      {a.level}
                    </span>
                  </div>
                  <div className="col-span-3">
                    <span className={`px-2 py-0.5 rounded text-[10px] font-semibold ${
                      a.status === 'open'
                        ? 'bg-blue-500/10 text-blue-500'
                        : a.status === 'acknowledged'
                        ? 'bg-emerald-500/10 text-emerald-600'
                        : 'bg-zinc-500/10 text-zinc-500'
                    }`}>
                      {a.status}
                      {a.acked_via && ` (${a.acked_via})`}
                    </span>
                  </div>
                  <div className="col-span-2 text-text-3 text-[11px]">
                    {new Date(a.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                  </div>
                  <div className="col-span-2 text-right">
                    {a.status === 'open' ? (
                      <button
                        onClick={() => handleAckAlert(a.id)}
                        className="px-2.5 py-1 text-[11px] font-semibold bg-emerald-600 text-white rounded hover:bg-emerald-700 transition-colors"
                      >
                        Acknowledge
                      </button>
                    ) : (
                      <span className="text-text-3 text-[11px]">—</span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
