import subprocess
import unittest
from pathlib import Path

class SupplyChain(unittest.TestCase):
    def test_dockerfile_structure_and_shell_syntax(self):
        root = Path(__file__).resolve().parents[1]
        lines = (root / 'Dockerfile').read_text().splitlines()
        instructions = [line for line in lines if line and not line.startswith('#')]
        stages = [line for line in instructions if line.startswith('FROM ')]
        self.assertEqual(len(stages), 2)
        for stage in stages:
            self.assertRegex(stage, r'@sha256:[a-f0-9]{64}(?: |$)')
        self.assertIn('COPY --from=fetch /opt/hls/hls.min.js /app/web/hls.min.js', instructions)
        self.assertIn('COPY vendor/components.json /app/vendor/components.json', instructions)
        for line in instructions:
            self.assertIn(line.split(' ', 1)[0], {'FROM', 'RUN', 'COPY', 'ENV', 'USER', 'EXPOSE', 'CMD'})
            if line.startswith('RUN '):
                subprocess.run(['sh', '-n', '-c', line[4:]], check=True)
                self.assertNotRegex(line, r'\b(?:npm|npx)\s+(?:install|ci|exec)')

    def test_official_downloads_retry_connection_refused_without_weakening_hashes(self):
        root=Path(__file__).resolve().parents[1]
        for name,count in [('Dockerfile',2),('.github/workflows/ci.yml',1)]:
            lines=[line for line in (root/name).read_text().splitlines() if 'curl ' in line and 'https://github.com/' in line]
            self.assertEqual(len(lines),count)
            for line in lines:
                self.assertIn("--proto '=https' --proto-redir '=https'",line)
                self.assertIn('--retry 4 --retry-connrefused --retry-max-time 180 --connect-timeout 15 --max-time 120',line)
            self.assertIn('sha256sum -c -',(root/name).read_text())

    def test_apt_refreshes_on_failure_and_fails_closed(self):
        import os
        import tempfile
        root = Path(__file__).resolve().parents[1]
        script = root / 'deploy/install-apt.sh'
        subprocess.run(['sh', '-n', str(script)], check=True)
        for scenario, expected, calls in (
            ('retry', 0, ['update', 'upgrade', 'install', 'update', 'upgrade', 'install']),
            ('always-fail', 1, ['update', 'upgrade', 'install'] * 3),
            ('update-fail', 1, ['update'] * 3),
        ):
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as d:
                p = Path(d)
                # Mock all system-changing commands: no host APT or deletion.
                mock = p / 'apt-get'
                mock.write_text("""#!/bin/sh
for arg in "$@"; do
    case "$arg" in update|upgrade|install) action="$arg"; break;; esac
done
printf '%s\n' "$action" >> "$TEST_LOG"
case "$TEST_MODE:$action" in
    update-fail:update) exit 100;;
    always-fail:install) exit 100;;
    retry:install)
        if [ ! -f "$TEST_FLAG" ]; then : > "$TEST_FLAG"; exit 100; fi;;
esac
exit 0
""")
                for name in ('rm','sleep'):
                    (p/name).write_text('#!/bin/sh\nexit 0\n')
                for name in ('apt-get','rm','sleep'):
                    (p/name).chmod(0o700)
                env = {**os.environ,'PATH':str(p)+':'+os.environ['PATH'],
                       'TEST_LOG':str(p/'log'),'TEST_FLAG':str(p/'flag'),'TEST_MODE':scenario}
                result = subprocess.run(['sh', str(script), 'python3'], env=env, capture_output=True, timeout=5)
                self.assertEqual(result.returncode, expected, result.stderr.decode())
                self.assertEqual((p/'log').read_text().splitlines(), calls)
