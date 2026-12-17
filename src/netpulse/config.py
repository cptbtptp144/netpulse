"""Strict target and JSON configuration parsing."""
import ipaddress
import json
import math
import re
from pathlib import Path
from typing import List, Optional
from urllib.parse import urlsplit

from .models import TargetConfig

EXAMPLE = {"targets": [
    {"name": "Website", "target": "https://example.com/", "timeout": 5},
    "tcp://example.com:443",
    "dns://example.com",
]}


def positive_seconds(value: float) -> float:
    if type(value) not in (int, float) or not 0 < value < math.inf:
        raise ValueError("expected a positive, finite timeout or interval")
    return float(value)


def parse_target(target: str, name: str = "", timeout: Optional[float] = None) -> TargetConfig:
    if not isinstance(name, str) or (name and not name.isprintable()):
        raise ValueError("name must be printable text")
    if timeout is not None:
        timeout = positive_seconds(timeout)
    if not isinstance(target, str) or not re.fullmatch(r'[!-~]+', target):
        raise ValueError("expected an ASCII URL without whitespace")
    url = urlsplit(target)
    if url.scheme not in ("http", "https", "tcp", "dns"):
        raise ValueError("expected http://, https://, tcp:// or dns://")
    host, port = url.hostname, url.port
    if not host or '@' in url.netloc or '#' in target or port == 0:
        raise ValueError("invalid host, credentials, fragment or port")
    if ':' in host:
        ipaddress.IPv6Address(host)
        authority = f'[{host}]'
    else:
        labels = host.removesuffix('.').split('.')
        if len(host) > 254 or not all(re.fullmatch(r'[a-z0-9_-]{1,63}', s) for s in labels):
            raise ValueError("invalid hostname")
        authority = host
    if port is not None:
        authority += f':{port}'
    if authority != url.netloc.lower():
        raise ValueError("invalid host or port syntax")
    if url.scheme in ('tcp', 'dns') and (url.path or '?' in target):
        raise ValueError("TCP and DNS targets cannot have paths or queries")
    if url.scheme == 'tcp' and port is None:
        raise ValueError("TCP requires an explicit port")
    if url.scheme == 'dns' and port is not None:
        raise ValueError("DNS does not accept a port")
    kind = 'http' if url.scheme == 'https' else url.scheme
    port = port or {'http': 80, 'https': 443}.get(url.scheme)
    return TargetConfig(target, kind, host, port, name, timeout)


def load_config(path: str) -> List[TargetConfig]:
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(data, dict) or set(data) != {'targets'}:
        raise ValueError("expected a JSON object with a targets array")
    items = data['targets']
    if not isinstance(items, list) or not items:
        raise ValueError("targets must be a non-empty array")
    targets = []
    for index, item in enumerate(items):
        try:
            if isinstance(item, str):
                item = {'target': item}
            if (not isinstance(item, dict) or 'target' not in item
                    or set(item) - {'target', 'name', 'timeout'}):
                raise ValueError("expected target and optional name, timeout")
            targets.append(parse_target(**item))
        except ValueError as exc:
            raise ValueError(f'targets[{index}]: {exc}') from exc
    return targets
