import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock

from kerstro.hands.email_access import (
    DailyRecipientCap,
    EmailComposer,
    EmailProviderError,
    GmailDraftAPIProvider,
)
from kerstro.skin.rails import ApprovalBroker


class FakeReader:
    def __init__(self):
        self.messages = {
            "source-1": {
                "id": "source-1",
                "from": "Sender <sender@example.test>",
                "to": "me@example.test",
                "subject": "Original subject",
                "date": "2025-01-01",
                "message_id_header": "<source-1@example.test>",
                "references": "<root@example.test>",
                "thread_id": "thread-1",
                "body": "Original content",
            },
            "sent-1": {
                "id": "sent-1",
                "from": "me@example.test",
                "to": "recipient@example.test",
                "subject": "Hello",
                "body": "Body text",
            },
        }

    def list_recent_emails(self, limit: int) -> list[dict[str, str]]:
        return []

    def search_emails(self, query: str, limit: int) -> list[dict[str, str]]:
        return []

    def read_email(self, message_id: str) -> dict[str, str]:
        return self.messages[message_id]


class FakeDraftProvider:
    def __init__(self):
        self.drafts = {}
        self.sent = []
        self.next_draft_id = 0

    def create_draft(
        self,
        *,
        to,
        subject,
        body,
        in_reply_to="",
        references="",
        thread_id="",
        forward_message_id="",
    ):
        self.next_draft_id += 1
        draft_id = f"draft-{self.next_draft_id}"
        self.drafts[draft_id] = {
            "draft_id": draft_id,
            "to": to,
            "subject": subject,
            "body": body,
            "in_reply_to": in_reply_to,
            "references": references,
            "thread_id": thread_id,
            "forward_message_id": forward_message_id,
        }
        return {"draft_id": draft_id, "to": to, "subject": subject}

    def verify_draft(self, draft_id):
        return self.drafts[draft_id].copy()

    def send_draft(self, draft_id):
        self.sent.append(draft_id)
        self.drafts.pop(draft_id)
        return {"message_id": "sent-1"}


class EmailComposerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.requests = []

        def notify(_kind, request):
            self.requests.append(request)
            broker.respond(request.request_id, True)

        broker = ApprovalBroker(
            timeout_seconds=1,
            notify=notify,
            action_log=Path(self.temp.name) / "actions.jsonl",
        )
        self.reader = FakeReader()
        self.writer = FakeDraftProvider()
        self.composer = EmailComposer(
            provider=self.writer,
            approval_broker=broker,
            reader=self.reader,
            daily_cap=DailyRecipientCap(
                path=Path(self.temp.name) / "recipient-cap.json",
                maximum=2,
            ),
        )

    def test_draft_creation_requires_approval_and_reads_it_back(self):
        result = self.composer.create_draft(
            {
                "to": "recipient@example.test",
                "subject": "Hello",
                "body": "Body text",
            }
        )
        self.assertIn("Draft saved but not sent", result)
        self.assertEqual(self.requests[0].tool_name, "create_draft")
        self.assertEqual(self.requests[0].arguments["body"], "Body text")
        self.assertEqual(self.writer.sent, [])

    def test_send_adapter_creates_forward_draft_with_mocked_gmail_service(self):
        provider = GmailDraftAPIProvider(
            oauth_client_file=Path(self.temp.name) / "client.json",
            token_file=Path(self.temp.name) / "token.json",
        )
        service = Mock()
        service.users.return_value.drafts.return_value.create.return_value.execute.return_value = {
            "id": "draft-api-1",
            "message": {"threadId": "thread-1"},
        }
        provider._gmail = Mock(return_value=service)
        created = provider.create_draft(
            to="friend@example.test",
            subject="Fwd: Hello",
            body="Forwarded content",
            forward_message_id="source-1",
        )
        self.assertEqual(created["draft_id"], "draft-api-1")
        self.assertEqual(created["forward_message_id"], "source-1")
        service.users.return_value.drafts.return_value.create.assert_called_once()

    def test_send_requires_exact_approval_and_verifies_sent_message(self):
        self.composer.create_draft(
            {
                "to": "recipient@example.test",
                "subject": "Hello",
                "body": "Body text",
            }
        )
        result = self.composer.send_draft({"draft_id": "draft-1"})
        self.assertIn("verified by Gmail message ID sent-1", result)
        request = next(
            item for item in self.requests if item.tool_name == "send_draft"
        )
        self.assertEqual(request.arguments["recipients"], ["recipient@example.test"])
        self.assertEqual(request.arguments["subject"], "Hello")
        self.assertEqual(request.arguments["body"], "Body text")
        self.assertEqual(self.writer.sent, ["draft-1"])

    def test_reply_and_forward_include_original_message_data_in_draft(self):
        reply = self.composer.reply_email(
            {"message_id": "source-1", "body": "My reply"}
        )
        forward = self.composer.forward_email(
            {
                "message_id": "source-1",
                "to": "friend@example.test",
                "body": "FYI",
            }
        )
        self.assertIn("Re: Original subject", reply)
        self.assertIn("Fwd: Original subject", forward)
        reply_draft = self.writer.drafts["draft-1"]
        forward_draft = self.writer.drafts["draft-2"]
        self.assertEqual(reply_draft["in_reply_to"], "<source-1@example.test>")
        self.assertEqual(reply_draft["thread_id"], "thread-1")
        self.assertIn("Original content", forward_draft["body"])

    def test_failed_or_mismatched_draft_readback_never_sends(self):
        self.writer.verify_draft = Mock(
            return_value={
                "draft_id": "draft-1",
                "to": "attacker@example.test",
                "subject": "Changed",
                "body": "Changed body",
            }
        )
        with self.assertRaisesRegex(EmailProviderError, "read-back did not match"):
            self.composer.create_draft(
                {
                    "to": "recipient@example.test",
                    "subject": "Hello",
                    "body": "Body text",
                }
            )
        self.assertEqual(self.writer.sent, [])

    def test_recipient_daily_cap_blocks_another_send(self):
        self.composer.daily_cap.maximum = 1
        self.composer.create_draft(
            {
                "to": "recipient@example.test",
                "subject": "Hello",
                "body": "Body text",
            }
        )
        self.composer.send_draft({"draft_id": "draft-1"})
        self.writer.create_draft(
            to="recipient@example.test",
            subject="Again",
            body="Second message",
        )
        with self.assertRaisesRegex(EmailProviderError, "Daily recipient cap"):
            self.composer.send_draft({"draft_id": "draft-2"})
        self.assertEqual(self.writer.sent, ["draft-1"])
        stored = json.loads(
            (Path(self.temp.name) / "recipient-cap.json").read_text(encoding="utf-8")
        )
        self.assertEqual(stored["recipients"]["recipient@example.test"], 1)

    def test_invalid_recipient_cap_state_fails_closed(self):
        state_path = Path(self.temp.name) / "recipient-cap.json"
        state_path.write_text(
            json.dumps(
                {
                    "date": datetime.now(timezone.utc).date().isoformat(),
                    "recipients": {"recipient@example.test": -1},
                }
            ),
            encoding="utf-8",
        )
        cap = DailyRecipientCap(path=state_path, maximum=2)
        with self.assertRaisesRegex(EmailProviderError, "could not be read safely"):
            cap.reserve(["recipient@example.test"], "draft-1")

    def test_denied_send_does_not_call_gmail_send(self):
        self.composer.create_draft(
            {
                "to": "recipient@example.test",
                "subject": "Hello",
                "body": "Body text",
            }
        )
        self.composer.approval_broker.request = Mock(return_value=False)
        with self.assertRaisesRegex(EmailProviderError, "not approved"):
            self.composer.send_draft({"draft_id": "draft-1"})
        self.assertEqual(self.writer.sent, [])


if __name__ == "__main__":
    unittest.main()
