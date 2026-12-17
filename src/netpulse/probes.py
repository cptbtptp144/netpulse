"""Bounded asynchronous health checks. Each timeout covers the whole probe."""
import asyncio
import socket
import ssl
import time
from dataclasses import replace
from datetime import datetime, timezone
from typing import Iterable
from urllib.parse import urlsplit

from .config import positive_seconds
from .models import ProbeResult, SummaryReport, TargetConfig, TLSInfo


def _certificate(peer: dict, warn_days: int) -> TLSInfo:
    expiry = ssl.cert_time_to_seconds(peer['notAfter'])
    days = int((expiry - time.time()) // 86400)
    return TLSInfo(datetime.fromtimestamp(expiry, timezone.utc).isoformat(),
                   days, days <= warn_days)


async def _http(target: TargetConfig, warn_days: int) -> ProbeResult:
    url = urlsplit(target.target)
    context = ssl.create_default_context() if url.scheme == 'https' else None
    reader, writer = await asyncio.open_connection(target.host, target.port, ssl=context)
    try:
        tls = _certificate(writer.get_extra_info('peercert'), warn_days) if context else None
        path = url.path or '/'
        if url.query:
            path += '?' + url.query
        request = (f'GET {path} HTTP/1.1\r\nHost: {url.netloc}\r\n'
                   'Connection: close\r\nAccept: */*\r\n\r\n')
        writer.write(request.encode('ascii'))
        await writer.drain()
        while True:
            headers = await reader.readuntil(b'\r\n\r\n')
            fields = headers.split(b'\r\n', 1)[0].split()
            if (len(fields) < 2 or fields[0] not in (b'HTTP/1.0', b'HTTP/1.1')
                    or len(fields[1]) != 3 or not fields[1].isdigit()):
                raise ValueError('invalid HTTP response')
            status = int(fields[1])
            if status >= 200 or status == 101:
                break
        return ProbeResult(target, 200 <= status < 400, 0, f'HTTP {status}', status, tls)
    finally:
        writer.close()


async def _tcp(target: TargetConfig) -> ProbeResult:
    _, writer = await asyncio.open_connection(target.host, target.port)
    writer.close()
    return ProbeResult(target, True, 0, 'Connected')


async def _dns(target: TargetConfig) -> ProbeResult:
    records = await asyncio.get_running_loop().getaddrinfo(
        target.host, None, type=socket.SOCK_STREAM)
    addresses = sorted({record[4][0] for record in records})
    return ProbeResult(target, bool(addresses), 0, ', '.join(addresses) or 'No addresses')


async def _measure(target, timeout, operation, *args) -> ProbeResult:
    seconds = positive_seconds(target.timeout if target.timeout is not None else timeout)
    start = time.perf_counter()
    try:
        result = await asyncio.wait_for(operation(target, *args), seconds)
    except (asyncio.TimeoutError, TimeoutError):
        result = ProbeResult(target, False, 0, f'Timeout after {seconds:g}s')
    except (OSError, ValueError, EOFError, asyncio.LimitOverrunError) as exc:
        result = ProbeResult(target, False, 0, str(exc) or type(exc).__name__)
    return replace(result, latency_ms=round((time.perf_counter() - start) * 1000, 2))


async def probe_http(target: TargetConfig, timeout: float = 5,
                     warn_cert_days: int = 14) -> ProbeResult:
    return await _measure(target, timeout, _http, warn_cert_days)


async def probe_tcp(target: TargetConfig, timeout: float = 5) -> ProbeResult:
    return await _measure(target, timeout, _tcp)


async def probe_dns(target: TargetConfig, timeout: float = 5) -> ProbeResult:
    return await _measure(target, timeout, _dns)


async def run_probes(targets: Iterable[TargetConfig], concurrency: int = 10,
                     timeout: float = 5, warn_cert_days: int = 14) -> SummaryReport:
    """Keep input order and exclude time waiting for a slot from latency."""
    if concurrency < 1:
        raise ValueError('concurrency must be positive')
    slots = asyncio.Semaphore(concurrency)

    async def check(target):
        async with slots:
            if target.kind == 'http':
                return await probe_http(target, timeout, warn_cert_days)
            if target.kind == 'tcp':
                return await probe_tcp(target, timeout)
            if target.kind == 'dns':
                return await probe_dns(target, timeout)
            raise ValueError(f'unknown probe kind: {target.kind}')

    return SummaryReport(tuple(await asyncio.gather(*(check(t) for t in targets))))
