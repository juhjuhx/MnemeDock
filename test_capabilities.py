import json
import os
import unittest
from unittest.mock import patch
import capabilities as cap
import hub
import launch


class Features(unittest.TestCase):
    def setUp(self):
        env=patch.dict(os.environ,{},clear=True)
        env.start()
        self.addCleanup(env.stop)

    def test_search_disabled(self):
        self.assertEqual(cap.search_once('x')['status'],'DISABLED')

    def test_image_disabled_even_with_flag(self):
        os.environ['IMAGE_GEN_ENABLED']='1'
        self.assertEqual(cap.image_generate('x')['status'],'CAPABILITY_DISABLED')

    def test_brave_requires_key(self):
        os.environ.update(WEB_SEARCH_ENABLED='1',DOCK_SEARCH='brave')
        self.assertFalse(cap.search_enabled().enabled)

    def query(self,data):
        with patch('urllib.request.build_opener') as client:
            request=client.return_value.open
            request.return_value.__enter__.return_value.read.return_value=json.dumps(data).encode()
            result=cap.search_once('查核')
            return request.call_args.args[0],result['results']

    def test_wiki(self):
        os.environ['WEB_SEARCH_ENABLED']='1'
        req,rows=self.query({'query':{'pages':{'1':dict(title='T',pageid=1,extract='example')}}})
        self.assertEqual(rows[0]['url'],'https://zh.wikipedia.org/?curid=1')
        self.assertNotIn('X-subscription-token',req.headers)

    def test_brave(self):
        os.environ.update(WEB_SEARCH_ENABLED='1',DOCK_SEARCH='brave',BRAVE_SEARCH_KEY='private')
        req,rows=self.query(dict(web=dict(results=[dict(url='file:///x'),dict(url='https://example.org',title='T')])))
        self.assertEqual(len(rows),1)
        self.assertNotIn('private',req.full_url)
        self.assertIn('private',req.headers.values())

    def test_endpoint(self):
        self.assertEqual(launch.endpoint('https://example.org/v1/'),'https://example.org/v1/chat/completions')
        for bad in ['http://example.org','https://key@example.org','https://example.org?a=1','file:///tmp']:
            with self.assertRaises(ValueError):
                launch.endpoint(bad)

    def test_tunnel(self):
        self.assertIn('127.0.0.1:8435:127.0.0.1:8435',launch.tunnel('me@host'))
        with self.assertRaises(ValueError):
            launch.tunnel('-o proxy')

    def test_agent(self):
        self.assertEqual(hub.command('group/build','x')[3],'magpie/group/build')
        os.environ['DOCK_PROVIDER']='local'
        self.assertEqual(hub.command('m','x')[3],'local/m')
        os.environ['DOCK_AGENT']='codex'
        self.assertEqual(hub.command('m','x')[:2],['codex','exec'])
        os.environ['DOCK_AGENT']='other'
        with self.assertRaises(ValueError):
            hub.command('m','x')
