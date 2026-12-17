import io
import json
import socket
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from netpulse.cli import main
from netpulse.config import load_config, parse_target
from netpulse.formatters import format_report
from netpulse.models import ProbeResult, SummaryReport, TLSInfo


class FileTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'targets.json'

    def test_schemes(self):
        for url, kind, port in [('http://localhost', 'http', 80),
                                ('https://localhost', 'http', 443),
                                ('tcp://[::1]:8000', 'tcp', 8000),
                                ('dns://localhost', 'dns', None)]:
            with self.subTest(url=url):
                t = parse_target(url)
                self.assertEqual((t.kind, t.port), (kind, port))

    def test_bad_urls(self):
        for url in ('tcp://x', 'tcp://x:0', 'tcp://x:65536', 'dns://x:53',
                    'dns://x/path', 'file:///tmp', 'http://', 'http://a:b@x',
                    'http://x/\r\nInjected', 'https://x:', 'http://[::1]x'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                parse_target(url)

    def test_mixed_config(self):
        self.path.write_text(json.dumps({'targets': ['dns://localhost', {
            'name': 'test', 'target': 'tcp://localhost:80', 'timeout': 0.25}]}))
        dns, tcp = load_config(self.path)
        self.assertEqual(dns.host, 'localhost')
        self.assertEqual((tcp.name, tcp.timeout), ('test', 0.25))

    def test_invalid_configs(self):
        for data in ([], {}, {'targets': []}, {'targets': 'bad'}, {'targets': [None]},
                     {'targets': [{'target': 'dns://x', 'typo': 3}]}):
            self.path.write_text(json.dumps(data))
            with self.subTest(data=data), self.assertRaises(ValueError):
                load_config(self.path)

    def test_bad_timeouts(self):
        for value in (True, 0, -1, '5', float('nan'), float('inf')):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_target('dns://localhost', timeout=value)

    def invoke(self, *args):
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(io.StringIO()):
            try:
                code = main(args)
            except SystemExit as exc:
                code = exc.code
        return code, output.getvalue()

    def test_init_no_overwrite(self):
        args = ('init', '-f', str(self.path))
        self.assertEqual(self.invoke(*args)[0], 0)
        self.assertEqual(len(load_config(self.path)), 3)
        self.path.write_text('keep')
        self.assertEqual(self.invoke(*args)[0], 2)
        self.assertEqual(self.path.read_text(), 'keep')

    def test_version(self):
        self.assertEqual(self.invoke('--version'), (0, 'netpulse 2.0.0\n'))

    def test_check_file_and_url(self):
        self.path.write_text('{"targets":["dns://127.0.0.1"]}')
        code, text = self.invoke('check', '-f', str(self.path), '--format', 'json', 'dns://127.0.0.1')
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(text)['total'], 2)

    def test_watch_repeats_until_interrupt(self):
        with patch('netpulse.cli.asyncio.sleep', side_effect=[None, KeyboardInterrupt]) as sleep:
            code, text = self.invoke('check', '--watch', '2', 'dns://127.0.0.1')
        self.assertEqual(code, 130)
        self.assertEqual(text.count('1 checked, 0 failed'), 2)
        sleep.assert_awaited_with(2)

    def test_partial_failure(self):
        with socket.socket() as bound:
            bound.bind(('127.0.0.1', 0))
            code, text = self.invoke('check', 'dns://127.0.0.1',
                                     f'tcp://127.0.0.1:{bound.getsockname()[1]}', '--no-color')
        self.assertEqual(code, 1)
        self.assertIn('2 checked, 1 failed', text)

    def test_usage_errors(self):
        self.assertEqual(self.invoke('check')[0], 2)
        for flag, value in [('--watch', '0'), ('--timeout', 'nan'),
                            ('--warn-cert-days', '-1'), ('--concurrency', '0')]:
            with self.subTest(flag=flag):
                self.assertEqual(self.invoke('check', 'dns://localhost', flag, value)[0], 2)


class FormatTests(unittest.TestCase):
    def setUp(self):
        target = parse_target('https://example.com', name='Site|"A"')
        tls = TLSInfo('2030-01-01T00:00:00+00:00', 4, True)
        self.report = SummaryReport((ProbeResult(target, True, 125, 'HTTP 200', 200, tls),
                                     ProbeResult(target, False, 100, 'Timeout')))

    def test_table(self):
        plain = format_report(self.report, no_color=True)
        self.assertIn('WARN', plain)
        self.assertIn('FAIL', plain)
        self.assertNotIn('\033', plain)
        self.assertIn('\033', format_report(self.report))

    def test_json(self):
        report = json.loads(format_report(self.report, 'json'))
        self.assertEqual(report['failed'], 1)
        self.assertEqual(report['results'][0]['tls']['days_remaining'], 4)

    def test_markdown(self):
        text = format_report(self.report, 'markdown')
        self.assertIn(r'Site\|', text)
        self.assertEqual(len(text.splitlines()), 4)

    def test_prometheus(self):
        text = format_report(self.report, 'prometheus')
        self.assertIn(r'name="Site|\"A\""', text)
        self.assertIn('netpulse_tls_days_remaining{', text)
        self.assertIn('} 0.125\n', text)
        self.assertIn('index="1"} 0\n', text)
