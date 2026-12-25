import unittest
from unittest.mock import MagicMock, patch
from contextlib import contextmanager
from tests.support import temporary_workspace

class DiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.ctx = temporary_workspace()
        self.w = self.ctx.__enter__()
        self.client = self.w.app.test_client()
    def tearDown(self):
        self.ctx.__exit__(None, None, None)
    def test_missing_configuration_and_local_check(self):
        for stage in ('wordpress','media','openai','ftp'):
            r = self.client.post('/api/diagnostics/' + stage)
            self.assertEqual(r.json['status'], 'error')
        self.assertEqual(self.client.post('/api/diagnostics/local').json['status'], 'pass')
        self.assertEqual(self.client.post('/api/diagnostics/unknown').status_code, 400)
    def test_wordpress_and_media(self):
        self.client.post('/api/settings', json={'wp_url':'https://example.com','consumer_key':'a',
            'consumer_secret':'b','wp_user':'u','wp_password':'p'})
        response = MagicMock()
        response.json.return_value = {'capabilities':{'upload_files':True}}
        with patch.object(self.w,'wp',return_value=response) as wp:
            for stage in ('wordpress','media'):
                self.assertEqual(self.client.post('/api/diagnostics/'+stage).json['status'], 'pass')
            self.assertTrue(all(call.args[1] in ('GET','OPTIONS') for call in wp.call_args_list))
    def test_ai_and_ftp_checks(self):
        self.client.post('/api/settings', json={'openai_key':'test','ftp_host':'example.com',
            'ftp_user':'u','ftp_password':'p'})
        response = MagicMock(ok=True)
        ftp = MagicMock()
        ftp.pwd.return_value = '/downloads'
        @contextmanager
        def connection(_):
            yield ftp
        with patch('diagnostics.requests.get',return_value=response), patch('diagnostics.requests.post',return_value=response), patch.object(self.w,'ftp_connection',connection):
            for stage in ('openai','ai_generate','ftp'):
                self.assertEqual(self.client.post('/api/diagnostics/'+stage).json['status'], 'pass')
            ftp.storbinary.assert_not_called()
    def test_prefix_rendering(self):
        r = self.client.get('/', environ_overrides={'SCRIPT_NAME':'/gravity'})
        self.assertIn(b'/gravity/static/app.js', r.data)
        self.assertIn(b'"/gravity"', r.data)
