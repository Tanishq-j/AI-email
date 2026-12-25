import React from 'react';
import { Link } from 'react-router-dom';

export default function Privacy() {
  return (
    <div style={{ padding: '40px 24px', maxWidth: '750px', margin: '0 auto', color: 'var(--text-1)', lineHeight: 1.6 }}>
      <div style={{ marginBottom: '24px' }}>
        <Link to="/" style={{ color: 'var(--primary)', textDecoration: 'none', fontSize: '13px' }}>
          ← Back to Maileo
        </Link>
      </div>

      <h1 style={{ fontSize: '24px', fontWeight: 600, margin: '0 0 8px 0' }}>Privacy Policy</h1>
      <div style={{ fontSize: '12px', color: 'var(--text-3)', marginBottom: '24px' }}>
        Last Updated: November 18, 2026
      </div>

      <section style={{ marginBottom: '20px' }}>
        <h2 style={{ fontSize: '16px', fontWeight: 600 }}>1. Data Storage & Encryption at Rest</h2>
        <p style={{ fontSize: '13.5px', color: 'var(--text-2)' }}>
          Message content, suggested draft replies, AI reasoning, and third-party credentials are encrypted at rest in the database using authenticated symmetric encryption (MultiFernet) with cryptographic key rotation. Plaintext tokens and message bodies are never logged, exposed via public APIs, or persisted in unencrypted caches. Structured communication metadata (timestamps, recipient addresses, urgency scores) is preserved for inbox indexing.
        </p>
      </section>

      <section style={{ marginBottom: '20px' }}>
        <h2 style={{ fontSize: '16px', fontWeight: 600 }}>2. Google User Data</h2>
        <p style={{ fontSize: '13.5px', color: 'var(--text-2)' }}>
          When you connect your Google Account, Maileo accesses Gmail and Google Calendar solely to process inbound incoming emails for inbox triage, draft suggested replies, and check availability for scheduled events.
        </p>
        <p style={{ fontSize: '13.5px', color: 'var(--text-2)' }}>
          Maileo does not sell, lease, or transfer your Google user data to third parties, nor does it use email body content for advertising or general public model training.
        </p>
      </section>

      <section style={{ marginBottom: '20px' }}>
        <h2 style={{ fontSize: '16px', fontWeight: 600 }}>3. Data Retention & Organization Deletion</h2>
        <p style={{ fontSize: '13.5px', color: 'var(--text-2)' }}>
          Message content is retained for a maximum of 30 days, after which email and draft bodies are automatically purged. Non-content metadata and append-only audit records are retained for up to 365 days.
        </p>
        <p style={{ fontSize: '13.5px', color: 'var(--text-2)', marginTop: '8px' }}>
          Organization owners may initiate on-demand data deletion at any time via the admin console (content-only or full organization purge). Disconnecting an integration immediately revokes provider tokens and purges associated sync history.
        </p>
      </section>

      <section style={{ marginBottom: '20px' }}>
        <h2 style={{ fontSize: '16px', fontWeight: 600 }}>4. AI Providers & Processing Terms</h2>
        <p style={{ fontSize: '13.5px', color: 'var(--text-2)' }}>
          To provide intelligent triage, priority scoring, and draft generation, sanitized and trimmed snippets of email messages (up to 6,000 characters) are sent to configured AI inference providers. Email attachments and raw credentials are never transmitted to LLM providers.
        </p>
        <ul style={{ fontSize: '13px', color: 'var(--text-2)', paddingLeft: '20px', marginTop: '8px' }}>
          <li style={{ marginBottom: '6px' }}><strong>Groq Cloud API:</strong> Processes text ephemerally for high-speed classification. Customer prompts and completions are not used to train models and are retained for abuse detection for up to 30 days before purge.</li>
          <li style={{ marginBottom: '6px' }}><strong>Google Gemini API:</strong> Utilized strictly under billing-enabled Paid Services terms where customer prompts and completions are confidential and not used to train Google models. Unpaid public tier processing is strictly prohibited in compliance with EEA/UK data protection regulations.</li>
          <li><strong>Internal Rules Fallback:</strong> If external AI providers are unreachable or rate-limited, processing automatically falls back to an in-process deterministic heuristic engine without transmitting data externally.</li>
        </ul>
        <p style={{ fontSize: '13.5px', color: 'var(--text-2)', marginTop: '8px' }}>
          Maileo does not persist prompt texts, completions, or raw message bodies in operational usage logs or metric tables.
        </p>
      </section>

      <section style={{ marginBottom: '20px' }}>
        <h2 style={{ fontSize: '16px', fontWeight: 600 }}>5. Context Ingestion, Storage & Google Limited Use Statement</h2>
        <p style={{ fontSize: '13.5px', color: 'var(--text-2)' }}>
          To allow context-aware assistant features across connected platforms (Gmail, Slack, Jira, and customer-uploaded documents), Maileo utilizes an encrypted context store.
        </p>
        <ul style={{ fontSize: '13px', color: 'var(--text-2)', paddingLeft: '20px', marginTop: '8px' }}>
          <li style={{ marginBottom: '6px' }}><strong>Encryption at Rest:</strong> All stored context chunks are encrypted at rest using authenticated symmetric encryption (Fernet). Plaintext bodies are never retained in task queues, logs, or cache layers.</li>
          <li style={{ marginBottom: '6px' }}><strong>User Privacy Isolation:</strong> Historical email context indexed from Gmail is tagged strictly as private to the mailbox owner. It is cryptographically and logically isolated and never accessible to other organization members.</li>
          <li style={{ marginBottom: '6px' }}><strong>Ephemeral Slack Processing:</strong> By default, Slack context is transient and held strictly in worker memory cache during message synthesis; raw Slack messages are not persisted to database storage.</li>
          <li style={{ marginBottom: '6px' }}><strong>30-Day Retention:</strong> All indexed email and Jira context records are automatically purged after 30 days. Mailbox owners may also trigger an immediate purge of private context at any time.</li>
          <li><strong>Google Limited Use Compliance:</strong> Maileo's use and transfer of information received from Google APIs to any other app will adhere to the <a href="https://developers.google.com/terms/api-services-user-data-policy#additional_requirements_for_specific_api_scopes" target="_blank" rel="noopener noreferrer" style={{ color: 'var(--primary)' }}>Google API Services User Data Policy</a>, including the Limited Use requirements.</li>
        </ul>
      </section>
    </div>
  );
}
