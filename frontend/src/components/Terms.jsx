import React from 'react';
import { Link } from 'react-router-dom';

export default function Terms() {
  return (
    <div style={{ padding: '40px 24px', maxWidth: '750px', margin: '0 auto', color: 'var(--text-1)', lineHeight: 1.6 }}>
      <div style={{ marginBottom: '24px' }}>
        <Link to="/" style={{ color: 'var(--primary)', textDecoration: 'none', fontSize: '13px' }}>
          ← Back to Maileo
        </Link>
      </div>

      <h1 style={{ fontSize: '24px', fontWeight: 600, margin: '0 0 8px 0' }}>Terms of Service</h1>
      <div style={{ fontSize: '12px', color: 'var(--text-3)', marginBottom: '24px' }}>
        Last Updated: November 18, 2026
      </div>

      <section style={{ marginBottom: '20px' }}>
        <h2 style={{ fontSize: '16px', fontWeight: 600 }}>1. Demonstration Prototype</h2>
        <p style={{ fontSize: '13.5px', color: 'var(--text-2)' }}>
          Maileo is provided as an enterprise email intelligence and workflow automation demonstration system. By connecting your accounts, you understand that features are subject to rate limits, quota controls, and operator maintenance.
        </p>
      </section>

      <section style={{ marginBottom: '20px' }}>
        <h2 style={{ fontSize: '16px', fontWeight: 600 }}>2. Human-in-the-Loop Safeguards</h2>
        <p style={{ fontSize: '13.5px', color: 'var(--text-2)' }}>
          Maileo employs a human-in-the-loop architecture. Outgoing emails and reply drafts are created as suggestions and require human approval or explicit confirmation prior to transmission.
        </p>
      </section>

      <section style={{ marginBottom: '20px' }}>
        <h2 style={{ fontSize: '16px', fontWeight: 600 }}>3. Limitation of Liability</h2>
        <p style={{ fontSize: '13.5px', color: 'var(--text-2)' }}>
          Maileo is provided "as is" without warranty of any kind. Users are responsible for reviewing all draft replies and calendar proposals prior to sending.
        </p>
      </section>
    </div>
  );
}
