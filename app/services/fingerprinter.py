import asyncio
import hashlib
import shutil
from collections import OrderedDict
from functools import lru_cache

import numpy as np

from app.core.exceptions import FingerprintGenerationError
from app.core.logging import get_logger

logger = get_logger(__name__)

_FPCALC_TIMEOUT = 30
_CACHE_MAX = 256

# LRU cache keyed on MD5 hex of the raw PCM bytes.
# functools.lru_cache cannot wrap coroutines, so we use OrderedDict with
# move_to_end to get identical eviction semantics (maxsize=256).
_cache: OrderedDict[str, tuple[str, int]] = OrderedDict()


@lru_cache(maxsize=_CACHE_MAX)
def _parse_fpcalc_output(stdout_text: str) -> tuple[str, int]:
    """Parse fpcalc -raw stdout; raises FingerprintGenerationError on bad output."""
    fingerprint = ""
    duration = 0
    for line in stdout_text.splitlines():
        if line.startswith("FINGERPRINT="):
            fingerprint = line[12:].strip()
        elif line.startswith("DURATION="):
            duration = int(line[9:].strip())
    if not fingerprint:
        raise FingerprintGenerationError("fpcalc produced no FINGERPRINT value")
    return fingerprint, duration


def _cache_get(md5_hex: str) -> tuple[str, int] | None:
    if md5_hex in _cache:
        _cache.move_to_end(md5_hex)
        return _cache[md5_hex]
    return None


def _cache_put(md5_hex: str, result: tuple[str, int]) -> None:
    if md5_hex in _cache:
        _cache.move_to_end(md5_hex)
    _cache[md5_hex] = result
    if len(_cache) > _CACHE_MAX:
        _cache.popitem(last=False)


class Fingerprinter:
    async def generate(
        self, audio_array: np.ndarray, sample_rate: int = 44100
    ) -> tuple[str, int]:
        pcm_bytes = (audio_array * 32767).astype(np.int16).tobytes()
        md5_hex = hashlib.md5(pcm_bytes).hexdigest()  # noqa: S324 — non-crypto use

        cached = _cache_get(md5_hex)
        if cached is not None:
            logger.debug("fingerprint_cache_hit", md5=md5_hex)
            return cached

        try:
            proc = await asyncio.wait_for(
                asyncio.create_subprocess_exec(
                    "fpcalc",
                    "-raw",
                    "-length",
                    "120",
                    "-rate",
                    "44100",
                    "-channels",
                    "1",
                    "-stdin",
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                ),
                timeout=_FPCALC_TIMEOUT,
            )
            stdout_bytes, stderr_bytes = await asyncio.wait_for(
                proc.communicate(input=pcm_bytes),
                timeout=_FPCALC_TIMEOUT,
            )
        except TimeoutError as exc:
            raise FingerprintGenerationError("fpcalc timed out after 30 s") from exc
        except FileNotFoundError as exc:
            raise FingerprintGenerationError("fpcalc binary not found in PATH") from exc
        except Exception as exc:
            raise FingerprintGenerationError(f"fpcalc subprocess error: {exc}") from exc

        if proc.returncode != 0:
            stderr_msg = stderr_bytes.decode(errors="replace").strip()
            raise FingerprintGenerationError(
                f"fpcalc exited with code {proc.returncode}: {stderr_msg}"
            )

        try:
            result = _parse_fpcalc_output(stdout_bytes.decode())
        except FingerprintGenerationError:
            raise
        except Exception as exc:
            raise FingerprintGenerationError(
                f"failed to parse fpcalc output: {exc}"
            ) from exc

        _cache_put(md5_hex, result)
        logger.debug("fingerprint_generated", md5=md5_hex, duration=result[1])
        return result

    async def check_fpcalc_available(self) -> bool:
        return shutil.which("fpcalc") is not None
