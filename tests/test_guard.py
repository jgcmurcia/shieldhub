import subprocess, sys, unittest
class Guard(unittest.TestCase):
    def test_render(self):
        s=subprocess.check_output([sys.executable,'deploy/render_guard.py','10.253.254.2:5555'],text=True)
        self.assertIn('ip daddr 10.253.254.2 tcp dport 5555',s)
        self.assertIn('input_guard iifname "br-shieldhub" counter drop',s)
        self.assertNotIn('SHIELD_IPV4',s.splitlines()[-1])
    def test_bad_address(self):
        for value in ('8.8.8.8:5555','127.0.0.1:5555','192.168.1.1:0','192.168.1.1:5555;flush ruleset'):
            result=subprocess.run([sys.executable,'deploy/render_guard.py',value],capture_output=True)
            self.assertNotEqual(result.returncode,0)
