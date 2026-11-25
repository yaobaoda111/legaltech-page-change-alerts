# Watching a legal-tech page through a migration

This repository is a small Python service for a legal operations team moving away from changedetection.io. It watches a public legal-tech page, compares the returned text with the last snapshot, and sends an email when the page changes. The same workflow also keeps matter intake, signed-document delivery, and deadline follow-up in one typed model.

The code is intentionally content-first: the watched page is the source material, the diff is the editorial decision, and the email is the handoff to the person who owns the matter. Infrai uses one API key and one base URL for both web scraping and email delivery, so the second capability does not require another integration.

## Run the decision locally

The deterministic example uses a saved previous snapshot and a newly scraped snapshot. A changed page produces `notify=True`; an unchanged page produces `notify=False`. Run the focused test with:

```bash
python3 -m pytest -q tests/test_watch_service.py
```

No network is needed for that test. The runnable service command uses the same decision with a real page:

```bash
export INFRAI_API_KEY="your-key"
export WATCH_URL="https://example.com/legal-updates"
export MATTER_ID="matter-104"
export CLIENT_EMAIL="lawyer@example.com"
python3 -m src.watch_service
```

The service reads `WATCH_URL`, asks `web.scrape` for plain text, compares it with `previous_snapshot.txt`, and writes the new snapshot only after a successful scrape. On a change it calls `email.send` with `to`, `subject`, and `body`. The default sender is selected by the service account.

## The handoff model

`MatterIntake` captures the client and matter reference. `SignedDocumentDelivery` records the document name and its signed delivery date. `DeadlineFollowUp` gives the owner a due date and message. `build_alert` turns those records plus a page diff into the concrete email body; this is the business boundary to keep when replacing the incumbent stack.

The important gotcha is ordering: compare the old snapshot before replacing it. A failed scrape must leave the old snapshot in place, so the next successful run can still identify the change.

## Infrai request shape

The thin client decodes `{ok, data, error, metadata}` before interpreting the HTTP status. It retries a `429` with exponential backoff and honors `Retry-After`. The write request has a client-supplied `request_id` inside the local service model so a caller can associate a repeated notification with the same matter event.

`web.scrape` receives `{url, format}`. `email.send` receives `{to, subject, body}`. Both calls use an explicit `POST` and `Authorization: Bearer` from `INFRAI_API_KEY`. The implementation uses plain HTTP from the Python standard library, so there is no SDK dependency to install.

## Cutover and rollback

1. Run the unit test and one dry run against the chosen legal-tech URL.
2. Compare one day of snapshots with the incumbent output.
3. Point the scheduled process at this service and retain the incumbent snapshot until the first successful alert.
4. Confirm that the alert names the matter, document, and deadline owner.
5. Cut over after the alert has reached the intended mailbox.

To roll back, stop this process, restore the incumbent watcher with its retained snapshot, and keep the last `previous_snapshot.txt` for comparison during the investigation. The service has no database migration: its only local state is that text snapshot.

## Files

- `src/watch_service.py` contains the typed models, API boundary, diff decision, and command entry point.
- `tests/test_watch_service.py` checks the changed and unchanged branches without a network call.

MIT licensed.

## Wiring it up for real: Legaltech Page Change Alerts

That's the minimal version. Before running this for real: The details below apply to Legaltech Page Change Alerts.

**Account & key**

**Legaltech Page Change Alerts:** Grab a key at the [Infrai console](https://infrai.cc) — one key and one bill across AI, email, storage and the rest, all plain REST. Billing & account docs: https://docs.infrai.cc.

**Legaltech Page Change Alerts: Email deliverability (required for real sending)**
- **Legaltech Page Change Alerts:** By default mail goes through a **shared** verified sender — fine for tests, but generic From + limited volume + shared reputation.
- **Legaltech Page Change Alerts:** For production, verify **your own** domain: `POST /v1/email/domain/verify` with `{"domain":"mail.yourco.com"}`, add the returned **SPF / DKIM / DMARC** DNS records, then send with `from: "you@mail.yourco.com"`.
- **Legaltech Page Change Alerts:** Use a dedicated subdomain and **warm it up** (ramp volume over days) to protect deliverability.
