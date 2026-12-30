import unittest
from collections import deque
from detect import link_flags, record
class DetectionTests(unittest.TestCase):
    def test_blocked_subdomain(self):
        self.assertIn('Configured blocked domain',link_flags('https://sub.bad.example/a',{'bad.example'},set()))
        self.assertNotIn('Configured blocked domain',link_flags('https://notbad.example/a',{'bad.example'},set()))
    def test_trusted(self):
        self.assertEqual(link_flags('https://discord.example',set(),{'discord.example'}),set())
    def test_lookalike(self):
        self.assertIn('Possible Discord impersonation',link_flags('https://discord-fake.example',set(),set()))
        self.assertEqual(link_flags('https://discord.com/channels/1',set(),set()),set())
    def test_window(self):
        q=deque(); self.assertEqual(record(q,0,10),1); self.assertEqual(record(q,5,10),2); self.assertEqual(record(q,10,10),2)
    def test_invite(self):
        self.assertIn('Discord invite',link_flags('discord.gg/example',set(),set(),True))
if __name__=='__main__': unittest.main()
