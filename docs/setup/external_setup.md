# External Providers Setup Guide (Spec 02)

Step-by-step instructions for the operator to configure Google Cloud, Slack, and Atlassian (Jira) OAuth applications.

---

## 1. Google Cloud Console

1. Create or select a Google Cloud Project for Maileo Platform Connections.
2. Configure **OAuth consent screen**:
   - User Type: External
   - App Name: `Maileo`
   - User support email & Developer contact info: your admin email
   - Scopes to add:
     - `openid`
     - `email`
     - `https://www.googleapis.com/auth/gmail.readonly`
     - `https://www.googleapis.com/auth/gmail.send`
     - `https://www.googleapis.com/auth/calendar.events`
     - `https://www.googleapis.com/auth/calendar.freebusy`
   - Publishing Status:
     - For development: `Testing` (requires adding test user emails to allowlist; refresh tokens expire after 7 days).
     - For deployed demo: `In production` (unverified app warning; 100 new-user lifetime budget; no 7-day token expiry).
3. Create **OAuth 2.0 Client ID**:
   - Application type: Web application
   - Name: `Maileo Backend`
   - Authorized redirect URIs:
     - `https://<your-backend-domain>/api/v1/oauth/callback/google`
     - `http://localhost:8000/api/v1/oauth/callback/google` (local dev)
4. Set in `.env`:
   ```bash
   GOOGLE_OAUTH_CLIENT_ID=<client-id>
   GOOGLE_OAUTH_CLIENT_SECRET=<client-secret>
   GOOGLE_OAUTH_PUBLISHING_MODE=production_unverified # or testing
   ```

---

## 2. Slack App Configuration

1. Visit [api.slack.com/apps](https://api.slack.com/apps) and create a New App **from scratch**.
2. Go to **OAuth & Permissions**:
   - Add Redirect URL: `https://<your-backend-domain>/api/v1/oauth/callback/slack`
   - Add Bot Token Scopes:
     - `chat:write`
     - `channels:read`
     - `channels:join`
     - `channels:history`
     - `groups:read`
     - `groups:history`
     - `users:read`
     - `team:read`
3. Go to **Basic Information** -> App Credentials.
4. Set in `.env`:
   ```bash
   SLACK_CLIENT_ID=<client-id>
   SLACK_CLIENT_SECRET=<client-secret>
   ```

---

## 3. Atlassian Developer Console (Jira)

1. Visit [developer.atlassian.com/console/myapps](https://developer.atlassian.com/console/myapps) and create an **OAuth 2.0 (3LO) integration**.
2. Go to **Permissions**:
   - Add **Jira platform REST API**:
     - `read:jira-work`
     - `write:jira-work`
     - `read:jira-user`
   - Add **User identity API**:
     - `read:me`
3. Go to **Authorization**:
   - Add Callback URL: `https://<your-backend-domain>/api/v1/oauth/callback/jira`
4. Go to **Settings** -> App details -> retrieve Client ID and Secret.
5. Set in `.env`:
   ```bash
   ATLASSIAN_CLIENT_ID=<client-id>
   ATLASSIAN_CLIENT_SECRET=<client-secret>
   ```
