import json
from pathlib import Path
import tempfile
import unittest
import provision


class Provision(unittest.TestCase):
    def test_host_and_reuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            home=folder/'private data'
            link=provision.install(home,folder,provision.profile('group/chat'))
            self.assertTrue(link.is_file())
            self.assertEqual(provision.install(home,folder,None),link)
            with self.assertRaises(ValueError):
                provision.install(home,folder,provision.profile(target='me@desk'))
            cfg=json.loads((home/'profile.json').read_text())
            self.assertEqual(cfg['MAGPIE_BUILD_MODEL'],'group/chat')
            self.assertEqual(cfg['DOCK_ALLOW_REVIEW'],'no')
            self.assertNotIn('MAGPIE_KEY',cfg)

    def test_client(self):
        self.assertEqual(provision.profile(target='me@desk'),{'ssh':'me@desk'})
        with self.assertRaises(ValueError):
            provision.profile(target='-o ProxyCommand=bad')
        for name in ['magpie/test','', 'a b']:
            with self.assertRaises(ValueError):
                provision.profile(name)

    def test_no_clobber(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)
            existing=f/'existing'
            existing.write_text('keep')
            with self.assertRaises(ValueError):
                provision.write_new(existing,'other',0o700)
            self.assertEqual(existing.read_text(),'keep')

    def test_image_capability(self):
        from unittest.mock import patch
        import os
        import capabilities
        with patch.dict(os.environ,DOCK_IMAGE_BASE='https://example.org/v1',DOCK_IMAGE_MODEL='test',DOCK_ALLOW_IMAGES='yes'):
            self.assertTrue(capabilities.image_enabled().enabled)
