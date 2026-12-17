"""Configuration and report value objects."""
from dataclasses import asdict, dataclass
from typing import Optional, Tuple


class Serializable:
    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class TargetConfig(Serializable):
    target: str
    kind: str
    host: str
    port: Optional[int] = None
    name: str = ""
    timeout: Optional[float] = None


@dataclass(frozen=True)
class TLSInfo(Serializable):
    expires_at: str
    days_remaining: int
    warning: bool


@dataclass(frozen=True)
class ProbeResult(Serializable):
    target: TargetConfig
    ok: bool
    latency_ms: float
    detail: str
    status_code: Optional[int] = None
    tls: Optional[TLSInfo] = None


@dataclass(frozen=True)
class SummaryReport(Serializable):
    results: Tuple[ProbeResult, ...]

    @property
    def failed(self) -> int:
        return sum(not result.ok for result in self.results)

    def to_dict(self) -> dict:
        return {"total": len(self.results), "failed": self.failed,
                "results": [result.to_dict() for result in self.results]}
