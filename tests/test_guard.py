import subprocess, sys, unittest
class Guard(unittest.TestCase):
    def test_render(self):
        s=subprocess.check_output([sys.executable,'deploy/render_guard.py','10.253.254.2:5555','10.253.254.1','10.253.254.0/24','shield-ci-host','18097'],text=True)
        self.assertIn('ip daddr 10.253.254.2 tcp dport 5555',s)
        self.assertIn('ip saddr 10.253.254.0/24 tcp dport 8097 ct status dnat',s)
        self.assertIn('input_guard iifname "br-shieldhub" counter drop',s)
        self.assertNotIn('SHIELD_IPV4',s.splitlines()[-1])
    def test_bad_address(self):
        for value in ('8.8.8.8:5555','127.0.0.1:5555','192.168.1.1:0','192.168.1.1:5555;flush ruleset'):
            result=subprocess.run([sys.executable,'deploy/render_guard.py',value,'10.253.254.1','10.253.254.0/24','shield-ci-host','18097'],capture_output=True)
            self.assertNotEqual(result.returncode,0)
