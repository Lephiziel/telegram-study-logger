"""Local media decoding via PyAV; no FFmpeg executable or ASR dependencies."""

from pathlib import Path

import av
import numpy as np

SAMPLE_RATE = 16000


def decode_audio(path: str | Path, sampling_rate: int = SAMPLE_RATE) -> np.ndarray:
    frames = []
    with av.open(str(path)) as container:
        if not container.streams.audio:
            raise ValueError("MediaHasNoAudioStream")
        stream = container.streams.audio[0]
        resampler = av.AudioResampler(format="fltp", layout="mono", rate=sampling_rate)
        for frame in container.decode(stream):
            for decoded in resampler.resample(frame):
                frames.append(decoded.to_ndarray().reshape(-1))
        for decoded in resampler.resample(None):
            frames.append(decoded.to_ndarray().reshape(-1))
    return (
        np.concatenate(frames).astype(np.float32, copy=False)
        if frames
        else np.empty(0, np.float32)
    )
