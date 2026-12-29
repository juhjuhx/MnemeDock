"""Process policy and credential boundary. No sockets or private state."""
from unittest import TestCase, mock
from app import local_host as local


class LocalHostTest(TestCase):
    def setUp(self):
        self.host = local.Host()
        self.listener = ['p12','cPython','f3','n127.0.0.1:8435']
        self.files = ['p12','fcwd','n'+str(self.host.root),'ftxt','n'+local.PYTHON]

    def test_external_ssh_always_unverified(self):
        # No process listing provides proof of the negotiated host key.
        with mock.patch.object(local,'lines',return_value=['p12','cssh','n127.0.0.1:8435']) as query:
            with self.assertRaises(local.UnverifiedSSH):
                self.host.owner()
            query.assert_called_once()

    def test_unexpected_process(self):
        for fields in [
            [['p12','cPython3','n127.0.0.1:8435']],
            [self.listener + ['p13']],
            [self.listener, self.files[:4]+['n/tmp/Python']],
            [self.listener, self.files[:2]+['n/tmp']+self.files[3:]],
            [self.listener, self.files, [local.PYTHON+' -B other.py']],
            [self.listener, self.files, [local.PYTHON+' -B hub.py --debug']],
        ]:
            with self.subTest(fields=len(fields)), mock.patch.object(local,'lines',side_effect=fields):
                with self.assertRaises(ValueError):
                    self.host.owner()

    def test_socket_owner_before_send(self):
        for current, peer in [({'pid':2},'n127.0.0.1:8435->127.0.0.1:50001'),
                              ({'pid':1},'n127.0.0.1:8435->127.0.0.1:50002')]:
            with mock.patch.object(local.http.client,'HTTPConnection') as factory, \
                 mock.patch.object(self.host,'owner',return_value=current), \
                 mock.patch.object(local,'lines',return_value=[peer]):
                conn = factory.return_value
                conn.sock.getsockname.return_value = ('127.0.0.1',50001)
                with self.assertRaises(ValueError):
                    self.host.request({'pid':1},'/api',b'{}','synthetic')
                conn.request.assert_not_called()
                conn.close.assert_called_once()

    def test_replaced_after_send(self):
        with mock.patch.object(local.http.client,'HTTPConnection') as factory, \
             mock.patch.object(self.host,'owner',side_effect=[{'pid':1},{'pid':2}]), \
             mock.patch.object(local,'lines',return_value=['n127.0.0.1:8435->127.0.0.1:50001']):
            conn=factory.return_value
            conn.sock.getsockname.return_value=('127.0.0.1',50001)
            response=conn.getresponse.return_value
            response.version,response.status=10,200
            with self.assertRaises(ValueError):
                self.host.request({'pid':1},'/api',b'{}','synthetic')
            conn.request.assert_called_once()
            response.read1.assert_not_called()

    def test_official_launch_contract(self):
        root=str(self.host.root)
        home=str(local.Path.home())
        for flags in (' ',' -B ',' -EsB '):
            command=local.PYTHON+flags+root+'/launch.py'
            self.assertTrue(self.host.accepts(command,home))
            self.assertTrue(self.host.accepts(command,root))
            self.assertFalse(self.host.accepts(command,'/tmp'))
            self.assertFalse(self.host.accepts(command+' --work',home))
            self.assertFalse(self.host.accepts(command.replace(root,'/tmp'),home))
        self.assertFalse(self.host.accepts(local.PYTHON+' -B hub.py',home))
