"""Base provider interface, rate limiting, and fetch result containers."""

from __future__ import annotations
import threading
import time
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from genetool.core.models import CandidateOption, ErrorCode, SequenceRecord, TargetChoice


class FetchResult(BaseModel):
    """Result of a record fetch or candidate resolution operation."""
    success: bool
    record: Optional[SequenceRecord] = None
    raw_bytes: Optional[bytes] = None
    raw_filename: Optional[str] = None
    error_code: Optional[ErrorCode] = None
    error_message: Optional[str] = None
    suggested_action: Optional[str] = None
    candidates: List[CandidateOption] = Field(default_factory=list)
    size_bytes: Optional[int] = None
    is_too_large: bool = False
    is_cached: bool = False
    database: str = "ncbi"


class TokenBucketRateLimiter:
    """Thread-safe token bucket rate limiter to guarantee NCBI/UniProt compliance."""

    def __init__(self, requests_per_second: float = 3.0):
        self.rate = requests_per_second
        self.capacity = max(1.0, requests_per_second)
        self.tokens = self.capacity
        self.last_check = time.monotonic()
        self.lock = threading.Lock()

    def set_rate(self, requests_per_second: float) -> None:
        with self.lock:
            self.rate = requests_per_second
            self.capacity = max(1.0, requests_per_second)
            self.tokens = min(self.tokens, self.capacity)

    def acquire(self) -> None:
        """Blocks until a token is available."""
        while True:
            with self.lock:
                now = time.monotonic()
                elapsed = now - self.last_check
                self.last_check = now
                self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)

                if self.tokens >= 1.0:
                    self.tokens -= 1.0
                    return
                # Calculate sleep duration to next token
                needed = 1.0 - self.tokens
                sleep_sec = needed / self.rate
            time.sleep(max(0.01, sleep_sec))


class BaseProvider(ABC):
    """Abstract interface for sequence data providers."""

    @abstractmethod
    def fetch_record(
        self,
        accession: str,
        target_choice: TargetChoice = TargetChoice.AUTO,
        seq_start: Optional[int] = None,
        seq_stop: Optional[int] = None,
        strand: Optional[int] = None,
        force_large_download: bool = False,
    ) -> FetchResult:
        """Fetches a sequence record or returns candidates/errors."""
        pass

    @abstractmethod
    def check_record_size(self, accession: str) -> Optional[int]:
        """Pre-checks record length/size in bytes before downloading."""
        pass
