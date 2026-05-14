from unittest import TestCase
from unittest.mock import patch

from bridge import digest, notify


class NotifyTests(TestCase):
    def test_post_ntfy_includes_bearer_token_when_configured(self) -> None:
        with (
            patch.object(notify, "NTFY_URL", "http://ntfy.local/agents"),
            patch.object(notify, "NTFY_TOKEN", "tk_secret"),
            patch.object(notify.httpx, "post") as post,
        ):
            post.return_value.raise_for_status.return_value = None
            notify.post_ntfy(title="title", body="body", tags="bell", priority="high")

        post.assert_called_once_with(
            "http://ntfy.local/agents",
            content=b"body",
            headers={
                "Title": "title",
                "Tags": "bell",
                "Priority": "high",
                "Authorization": "Bearer tk_secret",
            },
            timeout=10.0,
        )
        post.return_value.raise_for_status.assert_called_once_with()

    def test_format_digest_handles_empty_and_non_empty_summaries(self) -> None:
        self.assertEqual(digest.format_digest({}), "(no sessions)")
        self.assertEqual(
            digest.format_digest({"proj": "- did work"}),
            "=== proj ===\n- did work",
        )
