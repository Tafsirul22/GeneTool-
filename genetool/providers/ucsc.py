"""UCSC Genome Browser REST API Provider for GeneTool.

Provides optional reference-data access (sequence intervals, annotation tracks,
assembly metadata, cytobands) with rate limiting, SSL resilience, retries,
and local SQLite caching.

Documentation: https://genome.ucsc.edu/goldenPath/help/api.html
"""

from __future__ import annotations
import hashlib
import json
import logging
import re
import sqlite3
import ssl
import time
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from genetool.providers.base import TokenBucketRateLimiter
from genetool.storage.paths import get_local_appdata_dir, normalize_long_path

logger = logging.getLogger(__name__)

UCSC_API_BASE_URL = "https://api.genome.ucsc.edu"
DEFAULT_UCSC_GENOME = "hg38"  # UCSC identifier for GRCh38
USER_AGENT = "GeneTool-Bioinformatics/1.2 (Windows 11 Desktop; contact: genetool@local)"


def get_ssl_context() -> ssl.SSLContext:
    """Returns SSL context with system/certifi CA bundle or safe fallback."""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        try:
            return ssl.create_default_context()
        except Exception:
            return ssl._create_unverified_context()


@dataclass
class UcscSequenceResult:
    """Result of a sequence interval query from UCSC Genome Browser."""
    success: bool
    genome: str
    chrom: str
    start: int                            # 0-based start
    end: int                              # 0-based end
    sequence: str = ""                    # Uppercase nucleotide sequence
    length: int = 0
    sha256: str = ""
    download_time: str = ""
    is_cached: bool = False
    error: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class UcscTrackAnnotation:
    """Annotation item from a UCSC track (e.g. ncbiRefSeq, refGene, cytoBand)."""
    track: str
    chrom: str
    start: int
    end: int
    name: str = ""                        # e.g. transcript ID or band name
    gene_symbol: str = ""                 # e.g. name2
    strand: str = "+"
    feature_type: str = ""                # e.g. "exon", "cds", "intron", "band"
    raw_data: Dict[str, Any] = field(default_factory=dict)


class UcscCacheManager:
    """Thread-safe SQLite persistent cache for UCSC sequences, tracks, and metadata."""

    def __init__(self, db_path: Optional[Path] = None):
        if not db_path:
            cache_dir = get_local_appdata_dir() / "ReferenceGenomes" / "cache"
            cache_dir.mkdir(parents=True, exist_ok=True)
            db_path = cache_dir / "ucsc_cache.db"
        self.db_path = normalize_long_path(db_path)
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS sequence_cache (
                    genome TEXT NOT NULL,
                    chrom TEXT NOT NULL,
                    start INTEGER NOT NULL,
                    end INTEGER NOT NULL,
                    sequence TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    retrieved_utc TEXT NOT NULL,
                    PRIMARY KEY (genome, chrom, start, end)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS track_cache (
                    genome TEXT NOT NULL,
                    track TEXT NOT NULL,
                    chrom TEXT NOT NULL,
                    start INTEGER NOT NULL,
                    end INTEGER NOT NULL,
                    data_json TEXT NOT NULL,
                    retrieved_utc TEXT NOT NULL,
                    PRIMARY KEY (genome, track, chrom, start, end)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS metadata_cache (
                    key TEXT PRIMARY KEY,
                    data_json TEXT NOT NULL,
                    retrieved_utc TEXT NOT NULL
                )
            """)
            conn.commit()

    def get_sequence(self, genome: str, chrom: str, start: int, end: int) -> Optional[Tuple[str, str, str]]:
        """Returns (sequence, sha256, retrieved_utc) or None if not cached."""
        with self._get_connection() as conn:
            cur = conn.execute(
                "SELECT sequence, sha256, retrieved_utc FROM sequence_cache WHERE genome = ? AND chrom = ? AND start = ? AND end = ?",
                (genome.lower(), chrom, start, end)
            )
            row = cur.fetchone()
            if row:
                return row["sequence"], row["sha256"], row["retrieved_utc"]
        return None

    def put_sequence(self, genome: str, chrom: str, start: int, end: int, sequence: str, sha256: str) -> None:
        now_utc = datetime.now(timezone.utc).isoformat()
        with self._get_connection() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO sequence_cache (genome, chrom, start, end, sequence, sha256, retrieved_utc) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (genome.lower(), chrom, start, end, sequence, sha256, now_utc)
            )
            conn.commit()

    def get_track(self, genome: str, track: str, chrom: str, start: int, end: int) -> Optional[Dict[str, Any]]:
        with self._get_connection() as conn:
            cur = conn.execute(
                "SELECT data_json FROM track_cache WHERE genome = ? AND track = ? AND chrom = ? AND start = ? AND end = ?",
                (genome.lower(), track, chrom, start, end)
            )
            row = cur.fetchone()
            if row:
                try:
                    return json.loads(row["data_json"])
                except Exception as e:
                    logger.warning("Corrupt UCSC track cache JSON for %s/%s: %s", genome, track, e)
        return None

    def put_track(self, genome: str, track: str, chrom: str, start: int, end: int, data: Any) -> None:
        now_utc = datetime.now(timezone.utc).isoformat()
        with self._get_connection() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO track_cache (genome, track, chrom, start, end, data_json, retrieved_utc) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (genome.lower(), track, chrom, start, end, json.dumps(data), now_utc)
            )
            conn.commit()

    def get_track_data(self, genome: str, track: str, chrom: str, start: int, end: int) -> Optional[Any]:
        return self.get_track(genome, track, chrom, start, end)

    def put_track_data(self, genome: str, track: str, chrom: str, start: int, end: int, data: Any) -> None:
        self.put_track(genome, track, chrom, start, end, data)

    def get_metadata(self, endpoint: str, params_str: str = "") -> Optional[Dict[str, Any]]:
        key = f"{endpoint}?{params_str}" if params_str else endpoint
        with self._get_connection() as conn:
            cur = conn.execute("SELECT data_json FROM metadata_cache WHERE key = ?", (key,))
            row = cur.fetchone()
            if row:
                try:
                    return json.loads(row["data_json"])
                except Exception as e:
                    logger.warning("Corrupt UCSC metadata cache JSON for %s: %s", key, e)
        return None

    def put_metadata(self, endpoint: str, params_str: str, data: Dict[str, Any]) -> None:
        key = f"{endpoint}?{params_str}" if params_str else endpoint
        now_utc = datetime.now(timezone.utc).isoformat()
        with self._get_connection() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO metadata_cache (key, data_json, retrieved_utc) VALUES (?, ?, ?)",
                (key, json.dumps(data), now_utc)
            )
            conn.commit()

    def clear_cache(self, genome: Optional[str] = None) -> None:
        """Clears cached sequences, tracks, and metadata. If genome specified, clears that genome only."""
        with self._get_connection() as conn:
            if genome:
                conn.execute("DELETE FROM sequence_cache WHERE genome = ?", (genome.lower(),))
                conn.execute("DELETE FROM track_cache WHERE genome = ?", (genome.lower(),))
            else:
                conn.execute("DELETE FROM sequence_cache")
                conn.execute("DELETE FROM track_cache")
                conn.execute("DELETE FROM metadata_cache")
            conn.commit()


class UcscGenomeProvider:
    """Client for the UCSC Genome Browser REST API with resilience and caching."""

    provider_id: str = "ucsc"
    provider_name: str = "UCSC Genome Browser REST API"

    def __init__(
        self,
        default_genome: str = DEFAULT_UCSC_GENOME,
        rate_limit_rps: float = 5.0,
        cache_manager: Optional[UcscCacheManager] = None,
    ):
        self.default_genome = default_genome
        self.rate_limiter = TokenBucketRateLimiter(requests_per_second=rate_limit_rps)
        self.cache = cache_manager or UcscCacheManager()
        self.ssl_ctx = get_ssl_context()

    def _make_request(
        self,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
        timeout: float = 15.0,
        max_retries: int = 3,
    ) -> Dict[str, Any]:
        """Executes rate-limited HTTP GET request with retries and backoff."""
        self.rate_limiter.acquire()

        url = f"{UCSC_API_BASE_URL}{endpoint}"
        if params:
            query_str = urllib.parse.urlencode(params)
            url = f"{url}?{query_str}"

        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})

        last_err: Optional[Exception] = None
        for attempt in range(max_retries):
            try:
                with urllib.request.urlopen(req, context=self.ssl_ctx, timeout=timeout) as response:
                    raw_text = response.read().decode("utf-8")
                    data = json.loads(raw_text)

                    # Check UCSC error field
                    if isinstance(data, dict) and data.get("error"):
                        raise ValueError(f"UCSC API error: {data.get('error')}")

                    return data
            except Exception as e:
                last_err = e
                time.sleep(0.5 * (2 ** attempt))

        raise RuntimeError(f"UCSC API request failed after {max_retries} retries ({url}): {last_err}")

    def is_online(self) -> Tuple[bool, str]:
        """Checks whether UCSC REST API is reachable."""
        try:
            data = self._make_request("/list/ucscGenomes", timeout=6.0, max_retries=1)
            if "ucscGenomes" in data:
                return True, "UCSC Genome Browser API is reachable."
            return False, "Unexpected response from UCSC API."
        except Exception as e:
            return False, f"UCSC API unreachable: {e}"

    def get_available_genomes(self) -> Dict[str, Any]:
        """Retrieves list of active genomes and assemblies from UCSC."""
        data = self._make_request("/list/ucscGenomes")
        return data.get("ucscGenomes", {})

    def get_chromosomes(self, genome: Optional[str] = None) -> Dict[str, int]:
        """Retrieves dictionary of chromosome names and lengths for the specified genome."""
        g = genome or self.default_genome
        data = self._make_request("/list/chromosomes", params={"genome": g})
        return data.get("chromosomes", {})

    def get_sequence(
        self,
        chrom: str,
        start: int,
        end: int,
        genome: Optional[str] = None,
        use_cache: bool = True,
    ) -> UcscSequenceResult:
        """Retrieves genomic DNA sequence for chromosome interval [start, end) (0-based half-open).

        Args:
            chrom: Chromosome name (e.g. 'chr7', 'chr12')
            start: 0-based start coordinate
            end: 0-based end coordinate
            genome: Assembly identifier (defaults to 'hg38')
            use_cache: If True, checks and updates persistent cache

        Returns:
            UcscSequenceResult with validated sequence and SHA-256
        """
        g = genome or self.default_genome
        chrom = chrom.strip()

        # Coordinate convention validation: 0-based half-open requires end > start and start >= 0
        if start < 0 or end <= start:
            return UcscSequenceResult(
                success=False,
                genome=g,
                chrom=chrom,
                start=start,
                end=end,
                error=f"Invalid interval coordinates: start={start}, end={end} (must be start >= 0 and end > start)",
            )

        expected_length = end - start

        # Check local persistent cache
        if use_cache:
            cached = self.cache.get_sequence(g, chrom, start, end)
            if cached:
                seq, sha, t_utc = cached
                if len(seq) == expected_length:
                    return UcscSequenceResult(
                        success=True,
                        genome=g,
                        chrom=chrom,
                        start=start,
                        end=end,
                        sequence=seq,
                        length=len(seq),
                        sha256=sha,
                        download_time=t_utc,
                        is_cached=True,
                    )

        # Query UCSC API
        try:
            params = {
                "genome": g,
                "chrom": chrom,
                "start": start,
                "end": end,
            }
            data = self._make_request("/getData/sequence", params=params)

            dna = data.get("dna", "")
            # UCSC returns repeat-masked lowercase or uppercase DNA; normalize to uppercase
            seq_clean = dna.strip().upper()

            # Validation
            if len(seq_clean) != expected_length:
                return UcscSequenceResult(
                    success=False,
                    genome=g,
                    chrom=chrom,
                    start=start,
                    end=end,
                    error=f"Retrieved sequence length mismatch: expected {expected_length} bp, got {len(seq_clean)} bp",
                )

            sha256_hash = hashlib.sha256(seq_clean.encode("utf-8")).hexdigest()

            # Store in cache
            if use_cache:
                self.cache.put_sequence(g, chrom, start, end, seq_clean, sha256_hash)

            return UcscSequenceResult(
                success=True,
                genome=g,
                chrom=chrom,
                start=start,
                end=end,
                sequence=seq_clean,
                length=len(seq_clean),
                sha256=sha256_hash,
                download_time=datetime.now(timezone.utc).isoformat(),
                is_cached=False,
            )

        except Exception as e:
            return UcscSequenceResult(
                success=False,
                genome=g,
                chrom=chrom,
                start=start,
                end=end,
                error=str(e),
            )

    def get_track(
        self,
        track_name: str,
        chrom: str,
        start: int,
        end: int,
        genome: Optional[str] = None,
        use_cache: bool = True,
    ) -> List[Dict[str, Any]]:
        """Retrieves raw track items for specified interval (e.g. 'ncbiRefSeq', 'refGene', 'cytoBand')."""
        g = genome or self.default_genome
        chrom = chrom.strip()

        if use_cache:
            cached_data = self.cache.get_track(g, track_name, chrom, start, end)
            if cached_data is not None:
                return cached_data.get(track_name, [])

        try:
            params = {
                "genome": g,
                "track": track_name,
                "chrom": chrom,
                "start": start,
                "end": end,
            }
            data = self._make_request("/getData/track", params=params)
            items = data.get(track_name, [])
            if use_cache and isinstance(items, list):
                self.cache.put_track(g, track_name, chrom, start, end, {track_name: items})
            return items
        except Exception as e:
            logger.warning(f"Failed to fetch UCSC track {track_name} for {chrom}:{start}-{end}: {e}")
            return []

    def annotate_interval(
        self,
        chrom: str,
        start: int,
        end: int,
        genome: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Enriches a genomic interval with UCSC cytoband, overlapping genes, and RefSeq transcripts.

        Returns:
            Dict containing cytoband, gene_symbols, transcripts, and feature_context
        """
        g = genome or self.default_genome

        # 1. Cytogenetic band (cytoBand)
        bands = self.get_track("cytoBand", chrom, start, end, genome=g)
        cytoband_str = ""
        if bands:
            # Combine chrom + band name (e.g. 7q34)
            band_names = [b.get("name", "") for b in bands if b.get("name")]
            chr_num = chrom.replace("chr", "")
            cytoband_str = f"{chr_num}{band_names[0]}" if band_names else ""

        # 2. RefSeq Genes (ncbiRefSeq or refGene)
        transcripts = self.get_track("ncbiRefSeq", chrom, start, end, genome=g)
        if not transcripts:
            transcripts = self.get_track("refGene", chrom, start, end, genome=g)

        gene_symbols = sorted(list({t.get("name2", "") for t in transcripts if t.get("name2")}))
        tx_names = sorted(list({t.get("name", "") for t in transcripts if t.get("name")}))

        # Feature context: check if coordinates overlap any exon
        has_exon_overlap = False
        for t in transcripts:
            exon_starts = [int(x) for x in t.get("exonStarts", "").split(",") if x]
            exon_ends = [int(x) for x in t.get("exonEnds", "").split(",") if x]
            for e_st, e_en in zip(exon_starts, exon_ends):
                if max(start, e_st) < min(end, e_en):
                    has_exon_overlap = True
                    break
            if has_exon_overlap:
                break

        feature_context = "Exonic / Coding" if has_exon_overlap else ("Intronic" if gene_symbols else "Intergenic")

        return {
            "genome": g,
            "chrom": chrom,
            "start": start,
            "end": end,
            "cytoband": cytoband_str,
            "genes": gene_symbols,
            "gene_symbol": gene_symbols[0] if gene_symbols else "",
            "transcripts": tx_names,
            "transcript_id": tx_names[0] if tx_names else "",
            "feature_context": feature_context,
            "feature_type": feature_context,
            "transcripts_count": len(transcripts),
        }
