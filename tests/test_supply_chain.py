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
