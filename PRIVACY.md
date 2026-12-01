# Privacy Policy

**Effective date:** 1 December 2026

Keel is a tracking-health auditor. This policy describes what happens to the event dictionary and the event file you give it.

## What Keel processes

When you upload a `dictionary.yaml` and an `events.jsonl` file, Keel reads those files to score the batch. The bytes are held in memory for that browser session so the dashboard can be redrawn. Scratch files used to run the scorer are deleted when the audit finishes. Keel does not keep a customer database of your events, and it does not store uploaded files permanently.

The app writes `report.html` on the machine that is running it so you can download that audit. The next audit overwrites that file. It is a report, not an archive.

The planted demo uses the sample files that ship with the repository. Those files are not your data.

## OpenAI

If an API key is configured, Keel sends the finding list to OpenAI (`gpt-4o-mini`) to write an executive summary and a short code fix for each break. A finding contains the event name, the break type, the property name, and a short description of the problem. Keel does not send the raw property values, so an email address or other payload value is not included in the prompt. If no API key is set, Keel does not call OpenAI.

OpenAI processes that request under its own terms. Keel does not use the response to train a model of its own.

## Cookies and tracking

Keel does not use cookies or a third-party tracker to follow you across sites. The app does not sell personal information.

## Contact

Questions about this policy: [ichamzoundi@gmail.com](mailto:ichamzoundi@gmail.com).
