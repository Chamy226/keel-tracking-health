# Privacy Policy

**Effective date:** 1 December 2026

Keel is a local-first, self-hosted auditor for event-tracking health. It runs on your machine or in a deployment you control. Keel is not a hosted service that receives your events on someone else's servers.

## What stays on the machine

You upload a dictionary and an event file for one audit. Those files are written to a temporary directory for that session and deleted as soon as the audit finishes, including when the audit fails. Keel does not keep a customer database of your events.

A self-hosted deployment may overwrite a sanitized `latest_audit.json` so a local automation can read the latest score. That file contains the health score, the event count, and findings limited to the event name, the break type, and the property name.

## What can leave the machine

Keel does not send raw event payloads, property values, or other personal data to an external model. A summary or a code fix is requested with sanitized metadata only: the event name, the break type, and the property name. Names such as `email`, `phone`, `name`, and `user_id` are rewritten to `identifier` before that request is built. PII findings currently come from email-shaped string values and phone-shaped values on `phone` properties; `name` and `user_id` property names alone are not classified as PII by the scorer. A local model, when one is running, receives the same sanitized metadata and does not leave the machine.

If no external model is configured, Keel does not make that request.

## Contact

Questions about this policy: [ichamzoundi@gmail.com](mailto:ichamzoundi@gmail.com).
