import importlib.util
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch


path = Path(__file__).parent / ".github/scripts/post_readme_to_discord.py"
spec = importlib.util.spec_from_file_location("discord_poster", path)
poster = importlib.util.module_from_spec(spec)
spec.loader.exec_module(poster)


class DiscordPosterTests(unittest.TestCase):
    def test_build_messages_uses_readme_sections_and_splits_long_content(self):
        readme = "\n".join(f"## {title}\n" + "x" * 4000 for title in poster.SECTIONS)
        messages = poster.build_messages(readme)
        self.assertTrue(all(len(message) <= poster.MAX_MESSAGE for message in messages))
        for title in poster.SECTIONS:
            self.assertTrue(any(f"**{title}**" in message for message in messages))
        with self.assertRaises(ValueError):
            poster.build_messages("## How to Play\nIncomplete")

    def test_posts_current_readme_without_mentions(self):
        class Response:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

        payloads = []

        def fake_open(request, timeout):
            self.assertTrue(request.full_url.endswith("?wait=true"))
            self.assertEqual(request.get_header("User-agent"), poster.USER_AGENT)
            payloads.append(json.loads(request.data))
            return Response()

        with patch.dict(os.environ, {"DISCORD_WEBHOOK": "https://discord.com/api/webhooks/123/fake-token"}), \
             patch.object(poster, "urlopen", side_effect=fake_open):
            poster.main()
        self.assertTrue(all(payload["allowed_mentions"] == {"parse": []} for payload in payloads))
        content = "\n".join(payload["content"] for payload in payloads)
        self.assertIn("**Recent Updates**", content)
        self.assertIn("Added section headers", content)
        self.assertIn(poster.DOWNLOAD_URL, content)
        self.assertIn("py desktop_game.py", content)
        self.assertIn("python3 desktop_game.py", content)
        self.assertIn("requirements-desktop.txt", content)
        self.assertNotIn("**How to Play**", content)
        self.assertNotIn("**Updates Coming Soon**", content)

    def test_rejects_github_endpoint_and_untrusted_hosts(self):
        for url in ("https://discord.com/api/webhooks/123/token/github",
                    "https://example.com/api/webhooks/123/token"):
            with patch.dict(os.environ, {"DISCORD_WEBHOOK": url}):
                with self.assertRaises(ValueError):
                    poster.main()


if __name__ == "__main__":
    unittest.main()
