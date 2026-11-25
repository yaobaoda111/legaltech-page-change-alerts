from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class InfraiError(RuntimeError):
    """An error returned in the Infrai response envelope."""


@dataclass(frozen=True)
class MatterIntake:
    matter_id: str
    client_name: str
    practice_area: str


@dataclass(frozen=True)
class SignedDocumentDelivery:
    document_name: str
    signed_on: date
    recipient: str


@dataclass(frozen=True)
class DeadlineFollowUp:
    due_on: date
    owner: str
    message: str


@dataclass(frozen=True)
class ChangeDecision:
    changed: bool
    old_snapshot: str
    new_snapshot: str


class InfraiClient:
    def __init__(self, api_key: str, base_url: str = "https://api.infrai.cc") -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")

    def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        for attempt in range(4):
            request = Request(
                self.base_url + path,
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            try:
                with urlopen(request, timeout=20) as response:
                    status = response.status
                    retry_after_header = response.headers.get("Retry-After")
                    raw = response.read().decode("utf-8")
            except HTTPError as error:
                status = error.code
                retry_after_header = error.headers.get("Retry-After")
                raw = error.read().decode("utf-8")
            except URLError as error:
                raise InfraiError(f"transport error: {error.reason}") from error

            if status == 429:
                try:
                    retry_after = float(retry_after_header) if retry_after_header else 2**attempt
                except ValueError:
                    retry_after = 2**attempt
                time.sleep(retry_after)
                continue

            try:
                envelope = json.loads(raw)
            except json.JSONDecodeError as error:
                raise InfraiError("Infrai returned invalid JSON") from error
            if not envelope.get("ok"):
                detail = envelope.get("error", {})
                raise InfraiError(str(detail))
            if status >= 500:
                raise InfraiError(f"Infrai service status {status}")
            return envelope
        raise InfraiError("request retries exhausted")

    def scrape_page(self, url: str) -> str:
        envelope = self._post("/v1/web/scrape", {"url": url, "format": "text"})
        data = envelope.get("data", {})
        return str(data.get("text", data.get("content", "")))

    def send_alert(self, recipient: str, subject: str, body: str) -> str:
        envelope = self._post(
            "/v1/email/send",
            {"to": recipient, "subject": subject, "body": body},
        )
        return str(envelope.get("data", {}).get("message_id", ""))


def decide_change(previous: str, current: str) -> ChangeDecision:
    return ChangeDecision(changed=previous != current, old_snapshot=previous, new_snapshot=current)


def build_alert(
    matter: MatterIntake,
    delivery: SignedDocumentDelivery,
    follow_up: DeadlineFollowUp,
    decision: ChangeDecision,
) -> str:
    if not decision.changed:
        return ""
    return (
        f"Matter {matter.matter_id} for {matter.client_name} changed.\n"
        f"Practice area: {matter.practice_area}\n"
        f"Signed document: {delivery.document_name} on {delivery.signed_on.isoformat()}\n"
        f"Follow-up owner: {follow_up.owner}; due {follow_up.due_on.isoformat()}\n"
        f"Next step: {follow_up.message}\n\n"
        f"Changed page text:\n{decision.new_snapshot}"
    )


def run_once(client: InfraiClient, snapshot_path: Path, url: str, recipient: str) -> bool:
    previous = snapshot_path.read_text(encoding="utf-8") if snapshot_path.exists() else ""
    current = client.scrape_page(url)
    decision = decide_change(previous, current)
    if not decision.changed:
        return False
    matter = MatterIntake(os.environ.get("MATTER_ID", "matter-unknown"), "Client", "legal operations")
    delivery = SignedDocumentDelivery("engagement-letter.pdf", date.today(), recipient)
    follow_up = DeadlineFollowUp(date.today(), "matter owner", "Review the changed page and update the matter")
    body = build_alert(matter, delivery, follow_up, decision)
    client.send_alert(recipient, f"Page change for {matter.matter_id}", body)
    snapshot_path.write_text(current, encoding="utf-8")
    return True


def main() -> None:
    key = os.environ.get("INFRAI_API_KEY")
    url = os.environ.get("WATCH_URL")
    recipient = os.environ.get("CLIENT_EMAIL")
    if not key or not url or not recipient:
        raise SystemExit("Set INFRAI_API_KEY, WATCH_URL, and CLIENT_EMAIL")
    changed = run_once(InfraiClient(key), Path("previous_snapshot.txt"), url, recipient)
    print("alert sent" if changed else "no change")


if __name__ == "__main__":
    main()
