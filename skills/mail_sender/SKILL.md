---
name: mail_sender
description: Formats and dispatches email summaries with generated workspace artifacts (used by scheduled tasks and report workflows).
enabled: true
---

# Mail Sender Skill

Use this skill when a user or scheduled task requests sending an email summary or attaching generated outputs.

## Guidelines
- Validate recipient addresses against `features.scheduler.allowed_recipient_domains` when configured.
- Include a concise executive summary in the email body and attach or link generated files from `outputs/`.
- Sending real external mail is gated by HITL confirmation unless triggered by an approved schedule.
