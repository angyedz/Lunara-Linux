"""Regression for input and screen capture sharing one QMP monitor."""
import importlib.util
from io import BytesIO
import json
from pathlib import Path
import re
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
SPEC = importlib.util.spec_from_file_location("setup_modes_qemu", HERE / "setup-modes-qemu.py")
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)
sys.path.pop(0)


class Monitor:
    def __init__(self):
        self.commands = []

    def write(self, request):
        packet = json.loads(request)
        self.commands.append(packet["execute"])
        if packet["execute"] == "screendump":
            Image.new("RGB", (4, 4), "black").save(packet["arguments"]["filename"])
        return len(request)

    def readline(self):
        return b'{"return": {}}\n'


class SetupModesQmpTest(unittest.TestCase):
    def test_select_and_capture_reuse_the_negotiated_stream(self):
        stream = Monitor()
        with tempfile.TemporaryDirectory() as work, patch.object(
            MOD.subprocess, "run", return_value=SimpleNamespace(stdout="Lunara\nLive Shell")
        ), patch.object(MOD.socket, "socket", side_effect=AssertionError("second QMP client")):
            directory = Path(work)
            MOD.QMP.command(stream, "qmp_capabilities")
            MOD.key(stream, "t")
            self.assertTrue(MOD.screen_has(stream, directory, re.compile("lunara live shell")))
            self.assertEqual(stream.commands, ["qmp_capabilities", "send-key", "screendump"])
            self.assertTrue((directory / "last-screen.png").is_file())

    def test_missing_frame_cannot_reuse_old_evidence(self):
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            (directory / "last-screen.png").write_bytes(b"old")
            with patch.object(MOD.QMP, "command"), self.assertRaisesRegex(RuntimeError, "framebuffer"):
                MOD.screen_has(BytesIO(), directory, re.compile("lunara"))
