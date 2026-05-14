import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from bridge import hero_code


class HeroCodeStateTests(TestCase):
    def test_session_index_reads_sessions_by_tmux_name(self) -> None:
        with TemporaryState() as state:
            state.write({
                "sessions": [
                    {
                        "number": 3,
                        "name": "dave",
                        "harness": "claude",
                        "directory": "/tmp/project",
                        "tmux_session": "hc_3_dave",
                        "status": "reviewing",
                    }
                ]
            })
            index = hero_code.session_index()

        self.assertEqual(index["hc_3_dave"].number, 3)
        self.assertEqual(index["hc_3_dave"].focus, "reviewing")

    def test_session_index_ignores_missing_state_file(self) -> None:
        with TemporaryState():
            self.assertEqual(hero_code.session_index(), {})

    def test_session_index_ignores_malformed_state_file(self) -> None:
        with TemporaryState() as state:
            state.path.write_text("{")
            self.assertEqual(hero_code.session_index(), {})


class TemporaryState:
    def __enter__(self) -> "TemporaryState":
        self.root = Path("/tmp") / "agent-bridge-test-hero-code"
        self.path = self.root / "sessions.json"
        if self.path.exists():
            self.path.unlink()
        self.root.mkdir(parents=True, exist_ok=True)
        self.patch = patch.object(hero_code, "state_path", return_value=self.path)
        self.patch.start()
        return self

    def __exit__(self, *args) -> None:
        self.patch.stop()
        if self.path.exists():
            self.path.unlink()

    def write(self, data: dict) -> None:
        self.path.write_text(json.dumps(data))
