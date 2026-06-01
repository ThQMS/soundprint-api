from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest

from app.core.exceptions import FingerprintGenerationError
from app.services.fingerprinter import Fingerprinter, _cache, _parse_fpcalc_output

pytestmark = pytest.mark.unit

# Minimal fpcalc stdout and the values it encodes
_STDOUT = b"FINGERPRINT=AQADtMmyZckSRYmSHEpyJIeSHEdy\nDURATION=30\n"
_FINGERPRINT = "AQADtMmyZckSRYmSHEpyJIeSHEdy"
_DURATION = 30

# Tiny silent audio array — realistic enough for the PCM conversion code path
_AUDIO = np.zeros(44100, dtype=np.float32)


@pytest.fixture(autouse=True)
def _clear_caches() -> None:
    """Reset the LRU cache and the OrderedDict LRU before and after every
    test so that cache-hits from previous tests cannot mask failures."""
    _parse_fpcalc_output.cache_clear()
    _cache.clear()
    yield
    _parse_fpcalc_output.cache_clear()
    _cache.clear()


def _make_proc(
    stdout: bytes = _STDOUT,
    stderr: bytes = b"",
    returncode: int = 0,
) -> MagicMock:
    """Build a minimal asyncio.Process-like mock."""
    proc = MagicMock()
    proc.returncode = returncode
    proc.communicate = AsyncMock(return_value=(stdout, stderr))
    return proc


# ─────────────────────────────────────────────────────────────────────────────
# Tests
# ─────────────────────────────────────────────────────────────────────────────

async def test_generate_returns_fingerprint_and_duration() -> None:
    """Happy path: subprocess succeeds and parsed values are returned."""
    proc = _make_proc()

    async def _create(*args: object, **kwargs: object) -> MagicMock:
        return proc

    with patch("asyncio.create_subprocess_exec", side_effect=_create):
        fingerprint, duration = await Fingerprinter().generate(_AUDIO)

    assert fingerprint == _FINGERPRINT
    assert duration == _DURATION


async def test_generate_raises_on_fpcalc_not_found() -> None:
    """FileNotFoundError from create_subprocess_exec → FingerprintGenerationError."""
    with patch("asyncio.create_subprocess_exec", side_effect=FileNotFoundError()):
        with pytest.raises(FingerprintGenerationError, match="not found"):
            await Fingerprinter().generate(_AUDIO)


async def test_generate_raises_on_timeout() -> None:
    """asyncio.TimeoutError propagates through wait_for to FingerprintGenerationError.

    Raising TimeoutError synchronously in the call that produces the coroutine
    argument to wait_for is equivalent: the exception is inside the try/except
    block and is caught by the except asyncio.TimeoutError clause.
    """
    with patch("asyncio.create_subprocess_exec", side_effect=asyncio.TimeoutError()):
        with pytest.raises(FingerprintGenerationError, match="timed out"):
            await Fingerprinter().generate(_AUDIO)


async def test_fpcalc_available_returns_bool() -> None:
    """check_fpcalc_available reflects whether shutil.which finds the binary."""
    fp = Fingerprinter()

    with patch("app.services.fingerprinter.shutil.which", return_value="/usr/local/bin/fpcalc"):
        assert await fp.check_fpcalc_available() is True

    with patch("app.services.fingerprinter.shutil.which", return_value=None):
        assert await fp.check_fpcalc_available() is False
