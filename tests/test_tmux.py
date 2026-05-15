from unittest import TestCase
from unittest.mock import patch

from bridge import tmux


class TmuxTargetTests(TestCase):
    def test_capture_pane_uses_exact_session_target(self) -> None:
        with patch.object(tmux, "_run", return_value="pane text") as run:
            self.assertEqual(tmux.capture_pane("proj:weird", lines=25), "pane text")

        run.assert_called_once_with(
            ["capture-pane", "-t", "proj:weird", "-p", "-S", "-25"]
        )

    def test_send_text_uses_exact_session_target_for_text_and_enter(self) -> None:
        with (
            patch.object(tmux, "_run") as run,
            patch.object(tmux.time, "sleep") as sleep,
        ):
            tmux.send_text("proj.1", "hello")

        self.assertEqual(
            [call.args[0] for call in run.call_args_list],
            [
                ["send-keys", "-t", "proj.1", "-l", "--", "hello"],
                ["send-keys", "-t", "proj.1", "Enter"],
            ],
        )
        sleep.assert_called_once_with(tmux.SEND_ENTER_DELAY_SECS)

    def test_send_keys_uses_exact_session_target(self) -> None:
        with patch.object(tmux, "_run") as run:
            tmux.send_keys("proj", ["Escape"])

        run.assert_called_once_with(["send-keys", "-t", "proj", "--", "Escape"])

    def test_send_keys_isolates_user_keys_from_tmux_flag_parsing(self) -> None:
        # Regression for the `tmux send-keys -X copy-pipe` flag-injection
        # path. Even a hostile key like "-X" must arrive as a positional
        # argument (after `--`), not as a tmux flag.
        with patch.object(tmux, "_run") as run:
            tmux.send_keys("proj", ["-X", "copy-pipe", "rm -rf /"])

        run.assert_called_once_with(
            ["send-keys", "-t", "proj", "--", "-X", "copy-pipe", "rm -rf /"]
        )

    def test_open_hc_command_center_opens_tmux_window(self) -> None:
        with patch.object(tmux, "_run") as run:
            tmux.open_hc_command_center("hc_1_dave")

        run.assert_called_once_with([
            "new-window",
            "-t",
            "hc_1_dave",
            "-n",
            "hc-command-center",
            "hc cc",
        ])

    def test_detach_clients_detaches_session_clients(self) -> None:
        with patch.object(tmux, "_run") as run:
            tmux.detach_clients("hc_1_dave")

        run.assert_called_once_with(["detach-client", "-s", "hc_1_dave"])
