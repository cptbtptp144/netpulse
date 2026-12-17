import asyncio
import socket
import socketserver
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import AsyncMock, MagicMock, patch

from netpulse.config import parse_target
from netpulse.probes import probe_dns, probe_http, probe_tcp, run_probes


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/slow':
            self.server.release.wait(3)
            return
        status = {'/ready?q=1': 200, '/redirect': 302}.get(self.path, 503)
        self.send_response(status)
        self.end_headers()

    def log_message(self, *args):
        pass


class Sink(socketserver.BaseRequestHandler):
    def handle(self):
        pass


class LocalServers:
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for server in (ThreadingHTTPServer(('127.0.0.1', 0), Handler),
                       socketserver.TCPServer(('127.0.0.1', 0), Sink)):
            thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
            thread.start()
            cls.addClassCleanup(server.server_close)
            cls.addClassCleanup(thread.join)
            cls.addClassCleanup(server.shutdown)
            if isinstance(server, ThreadingHTTPServer):
                server.release = threading.Event()
                cls.addClassCleanup(server.release.set)
                cls.http = f'http://127.0.0.1:{server.server_address[1]}'
            else:
                cls.tcp = f'tcp://127.0.0.1:{server.server_address[1]}'


class ProbeTests(LocalServers, unittest.IsolatedAsyncioTestCase):
    async def test_http_query(self):
        result = await probe_http(parse_target(self.http + '/ready?q=1'))
        self.assertTrue(result.ok)
        self.assertEqual(result.status_code, 200)
        self.assertGreaterEqual(result.latency_ms, 0)

    async def test_redirect_not_followed(self):
        result = await probe_http(parse_target(self.http + '/redirect'))
        self.assertTrue(result.ok)
        self.assertEqual(result.status_code, 302)

    async def test_http_failure(self):
        result = await probe_http(parse_target(self.http))
        self.assertFalse(result.ok)
        self.assertEqual(result.status_code, 503)

    async def test_timeout_override(self):
        result = await probe_http(parse_target(self.http + '/slow', timeout=0.1), timeout=5)
        self.assertFalse(result.ok)
        self.assertIn('Timeout after 0.1s', result.detail)

    async def test_tls_warning(self):
        reader = asyncio.StreamReader()
        reader.feed_data(b'HTTP/1.1 200 OK\r\n\r\n')
        writer = MagicMock()
        writer.drain = AsyncMock()
        writer.get_extra_info.return_value = {'notAfter': 'Jan  3 00:00:00 2030 GMT'}
        with patch('asyncio.open_connection', return_value=(reader, writer)) as connect, \
                patch('time.time', return_value=1893456000):
            result = await probe_http(parse_target('https://example.com'), warn_cert_days=2)
        self.assertTrue(connect.call_args.kwargs['ssl'].check_hostname)
        self.assertEqual(result.tls.days_remaining, 2)
        self.assertTrue(result.tls.warning)
        self.assertTrue(result.ok)
        writer.close.assert_called_once()

    async def test_tcp(self):
        self.assertTrue((await probe_tcp(parse_target(self.tcp))).ok)

    async def test_tcp_refused(self):
        with socket.socket() as bound:
            bound.bind(('127.0.0.1', 0))  # Reserve without listening.
            target = parse_target(f'tcp://127.0.0.1:{bound.getsockname()[1]}')
            result = await probe_tcp(target)
        self.assertFalse(result.ok)
        self.assertTrue(result.detail)

    async def test_dns_numeric(self):
        result = await probe_dns(parse_target('dns://127.0.0.1'))
        self.assertTrue(result.ok)
        self.assertEqual(result.detail, '127.0.0.1')

    async def test_dns_failure(self):
        with patch.object(asyncio.get_running_loop(), 'getaddrinfo', side_effect=socket.gaierror('missing')):
            result = await probe_dns(parse_target('dns://missing.invalid'))
        self.assertFalse(result.ok)
        self.assertIn('missing', result.detail)

    async def test_mixed_order(self):
        targets = [parse_target(url) for url in (self.http, self.tcp, 'dns://127.0.0.1')]
        report = await run_probes(targets)
        self.assertEqual([r.target for r in report.results], targets)
        self.assertEqual(report.failed, 1)

    async def test_concurrency_limit(self):
        active = peak = 0

        async def lookup(*args, **kwargs):
            nonlocal active, peak
            active += 1
            peak = max(active, peak)
            await asyncio.sleep(0)
            active -= 1
            return []

        with patch.object(asyncio.get_running_loop(), 'getaddrinfo', lookup):
            await run_probes([parse_target('dns://localhost')] * 6, concurrency=2)
        self.assertEqual(peak, 2)
