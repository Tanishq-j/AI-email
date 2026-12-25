# Notification Provider Notes & Spikes S1–S5 (Spec 02b)
**Date:** 2026-11-22  
**Status:** Verified from official provider documentation  
**Reference:** Spec 02b §3, §6

---

## 1. S1 — Twilio SMS & Voice Notes

- **Documentation:** [Twilio Programmable SMS API](https://www.twilio.com/docs/sms/api) & [Voice API](https://www.twilio.com/docs/voice/api)
- **Authentication:** HTTP Basic Auth with Twilio Account SID and Auth Token.
- **Trial Limitations:**
  - Recipients must be explicitly verified caller IDs in the Twilio console.
  - Sending to unverified numbers returns HTTP 400 with error code `21608` ("The number is unverified").
  - Twilio status callbacks deliver message status updates to `POST /api/v1/webhooks/twilio/status` signed with `X-Twilio-Signature` header (HMAC-SHA1 over URL and POST parameters).
- **Voice Calls:** Uses TwiML with `<Say voice="Polly.Joanna">` to read minimal critical alert text.
- **Handling in Maileo:**
  - Adapter maps trial restrictions to `channel_provider_state.mode = 'limited'`.
  - Recipient phone numbers are encrypted at rest with Fernet (`enc:v1:...`). Raw numbers never enter logs.

---

## 2. S2 — Telegram Bot

- **Documentation:** [Telegram Bot API](https://core.telegram.org/bots/api)
- **Cost:** Free tier via BotFather.
- **Deep Linking:** Binding user account uses `https://t.me/<bot_username>?start=<token>` where token is a single-use random hex token.
- **Message Sending:** `POST https://api.telegram.org/bot<token>/sendMessage` with JSON body:
  - `chat_id`: user's telegram chat ID.
  - `text`: minimal alert message.
  - `reply_markup`: inline keyboard with `Acknowledge` and `Snooze 15m` buttons.
- **Webhook Security:** Telegram sends updates to `POST /api/v1/webhooks/telegram/{path_secret}` with secret header `X-Telegram-Bot-Api-Secret-Token`.
- **Bot Blocked Handling:** When a user blocks the bot, Telegram returns HTTP 403 `bot was blocked by the user`. The adapter immediately sets `contact_methods.status = 'inactive'`.

---

## 3. S3 — Web Push (VAPID)

- **Specification:** RFC 8291 (Message Encryption for Web Push) & RFC 8292 (VAPID).
- **Keys:** VAPID public and private key pair generated via standard curve P-256.
- **Payload:** Strictly minimal JSON payload (`{"title": "Critical Alert", "body": "...", "url": "/ack/..."}`).
- **Expired Subscriptions:** Web push service returns HTTP 404 or 410 Gone when a push subscription has expired or unsubscribed. Adapter immediately marks contact method `removed`.

---

## 4. S4 — Android SMS Gateway (Optional / Operator-Run)

- **Architecture:** Open-source SMS gateway app (e.g. textbee or HTTP SMS) running on operator's Android phone.
- **Authentication:** Bearer token / API key in HTTP header.
- **Status:** Experimental; default disabled (`channel_provider_state.enabled = false`).

---

## 5. S5 — Terms & Privacy Notes

- **Twilio AUP:** Prohibits unconsented messaging; Maileo requires explicit 6-digit phone verification before sending any SMS.
- **Content Minimization:** Alert messages contain only: `"Critical: message from {sender}. Open Maileo."` No email subject or body text is included by default.
- **Retention:** Alerts and delivery logs are purged per configured retention schedule (default 90 days).
