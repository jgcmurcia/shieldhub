"""Audio routing for the multi-user gateway. Never guess duplication support."""
import re
import subprocess
import threading
import time

WEB = frozenset({'auto', 'aac'})  # AAC-only accepted for older clients
MODES = WEB | {'off', 'dup'}


def route(mode):
    return 'web' if mode in WEB else mode


def start_error(mode, confirmed, sdk):
    if mode == 'dup' and (sdk is None or sdk < 33):
        return 'TV + web requiere Android 13 o superior detectado. Elige Solo TV o Solo web.'
    if mode in WEB:
        if sdk is not None and sdk < 30:
            return 'El audio web requiere Android 11 o superior.'
        if confirmed is not True:
            return 'Confirma que quieres desviar el sonido de la TV a la web.'
    return None


class AndroidAudio:
    """One bounded, cached SDK probe per configured device, outside playback locks."""
    def __init__(self):
        self.lock = threading.Lock()
        self._sdk = None
        self._expires = 0

    def current(self):
        return self._sdk if time.monotonic() < self._expires else None

    def probe(self, hub):
        if not self.lock.acquire(False):
            return self.current()
        try:
            if time.monotonic() < self._expires:
                return self._sdk
            sdk = None
            try:
                if hub.connect():
                    result = hub.adb('-s', hub.device, 'shell', 'getprop', 'ro.build.version.sdk')
                    value = result.stdout.strip()
                    if result.returncode == 0 and re.fullmatch(rb'[1-9][0-9]?', value):
                        sdk = int(value)
            except (OSError, subprocess.TimeoutExpired):
                pass
            self._sdk = sdk
            self._expires = time.monotonic() + (300 if sdk is not None else 20)
            return sdk
        finally:
            self.lock.release()
