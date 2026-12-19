"""Audio routing without a real Shield."""
import subprocess
import unittest
from unittest.mock import Mock, patch

import app
import audio_routes
import direct


class AudioRoutes(unittest.TestCase):
    def test_device_probe_is_cached_and_scoped(self):
        hub = Mock(device='192.168.1.100:5555')
        hub.adb.return_value = Mock(returncode=0, stdout=b'30\n')
        audio = audio_routes.AndroidAudio()
        with patch.object(audio_routes.time, 'monotonic', return_value=10) as clock:
            self.assertEqual(audio.probe(hub), 30)
            self.assertEqual(audio.probe(hub), 30)
            hub.adb.assert_called_once_with('-s', hub.device, 'shell', 'getprop', 'ro.build.version.sdk')
            clock.return_value += 301
            self.assertIsNone(audio.current())
            hub.adb.return_value.stdout = b'33\r\n'
            self.assertEqual(audio.probe(hub), 33)

    def test_failed_probe_never_authorizes_duplication(self):
        for result in (Mock(returncode=1, stdout=b'33'), Mock(returncode=0, stdout=b'33 invalid'),
                       subprocess.TimeoutExpired('adb', 8), OSError()):
            hub = Mock()
            hub.adb.side_effect = [result]
            audio = audio_routes.AndroidAudio()
            self.assertIsNone(audio.probe(hub))
            self.assertIsNone(audio.probe(hub))
            hub.adb.assert_called_once()
            self.assertTrue(audio_routes.start_error('dup', True, audio.current()))

    def test_duplication_never_uses_exclusive_audio_as_fallback(self):
        for enabled, dup in [(True, True), (False, True), (False, False), (True, False)]:
            hls = app.scrcpy_command('device', '720', 'fifo', enabled, duplicate=dup)
            raw = direct.server_args('device', '12345678', app.PROFILES['720'], enabled, duplicate=dup)
            self.assertEqual('--no-audio' in hls, not enabled)
            self.assertEqual('audio=true' in raw, enabled)
            self.assertEqual('--audio-dup' in hls, enabled and dup)
            self.assertEqual('--audio-source=playback' in hls, enabled and dup)
            self.assertEqual('audio_dup=true' in raw, enabled and dup)
            self.assertEqual('audio_source=playback' in raw, enabled and dup)
