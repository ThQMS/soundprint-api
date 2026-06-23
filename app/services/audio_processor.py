import asyncio
import os
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

import librosa
import numpy as np
from fastapi import UploadFile

from app.core.config import settings
from app.core.exceptions import (
    AudioProcessingError,
    FileTooLargeError,
    UnsupportedFormatError,
)
from app.core.logging import get_logger

logger = get_logger(__name__)

_executor = ThreadPoolExecutor(max_workers=4)

_CHUNK_SIZE = 1024 * 1024  # 1 MB


class AudioProcessor:
    async def validate_and_decode(
        self, file: UploadFile
    ) -> tuple[np.ndarray, float, int]:
        if file.content_type not in settings.allowed_audio_formats:
            raise UnsupportedFormatError(file.content_type or "unknown")

        max_bytes = settings.max_file_size_mb * 1024 * 1024
        chunks: list[bytes] = []
        total = 0
        while True:
            chunk = await file.read(_CHUNK_SIZE)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise FileTooLargeError(settings.max_file_size_mb)
            chunks.append(chunk)

        content = b"".join(chunks)
        file_size = len(content)

        await file.seek(0)

        suffix = (
            "." + file.filename.rsplit(".", 1)[-1].lower()
            if file.filename and "." in file.filename
            else ".mp3"
        )

        tmp_path: str | None = None
        t0 = time.perf_counter()
        try:
            fd, tmp_path = tempfile.mkstemp(suffix=suffix)
            os.close(fd)
            with open(tmp_path, "wb") as fh:
                fh.write(content)

            loop = asyncio.get_event_loop()
            audio_array, _ = await loop.run_in_executor(
                _executor,
                lambda: librosa.load(tmp_path, sr=44100, mono=True),
            )

            duration = float(len(audio_array) / 44100)
            elapsed_ms = int((time.perf_counter() - t0) * 1000)

            logger.info(
                "audio_decoded",
                filename=file.filename,
                size_mb=round(file_size / 1024 / 1024, 3),
                duration_seconds=round(duration, 3),
                processing_ms=elapsed_ms,
            )

            return audio_array, duration, file_size

        except (FileTooLargeError, UnsupportedFormatError):
            raise
        except Exception as exc:
            raise AudioProcessingError(
                f"Cannot decode audio file: {exc}", original_error=exc
            ) from exc
        finally:
            if tmp_path and os.path.exists(tmp_path):
                os.unlink(tmp_path)


def get_audio_format_info(audio_array: np.ndarray, sr: int) -> dict[str, float]:
    rms = float(np.sqrt(np.mean(audio_array**2)))
    peak_amplitude = float(np.max(np.abs(audio_array)))

    frame_length = sr // 4  # 250 ms frames
    hop_length = frame_length // 2
    if len(audio_array) >= frame_length:
        frames = librosa.util.frame(
            audio_array, frame_length=frame_length, hop_length=hop_length
        )
        frame_rms = np.sqrt(np.mean(frames**2, axis=0))
        signal_power = float(np.percentile(frame_rms, 90))
        noise_power = float(np.percentile(frame_rms, 10))
        if noise_power > 0:
            estimated_snr = float(20 * np.log10(signal_power / noise_power))
        else:
            estimated_snr = float("inf")
    else:
        estimated_snr = 0.0

    return {
        "rms": rms,
        "peak_amplitude": peak_amplitude,
        "estimated_snr": estimated_snr,
    }
