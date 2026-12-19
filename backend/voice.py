"""Short, in-memory Mandarin transcription for the bedside microphone and system recorder."""

import io
from functools import lru_cache
from importlib.util import find_spec
from threading import Lock

from fastapi import APIRouter, HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool

from .setup_voice import MODEL_DIR


router = APIRouter(tags=["语音问询"])
MAX_BYTES = 8 * 1024 * 1024
SAMPLE_RATE = 16000
MAX_SECONDS = 30
recognition_lock = Lock()
NO_STORE = {"Cache-Control": "no-store"}


def installed():
    return all((MODEL_DIR / name).is_file() for name in ("model.int8.onnx", "tokens.txt")) and all(
        find_spec(name) for name in ("av", "numpy", "sherpa_onnx")
    )


@router.get("/bedside/prototype/voice-config.js", include_in_schema=False)
def voice_config():
    endpoint = '"/api/voice/transcribe"' if installed() else "null"
    return Response(f"window.BedsideVoiceApi = {endpoint};",
                    media_type="application/javascript", headers=NO_STORE)


@lru_cache(maxsize=1)
def recognizer():
    import sherpa_onnx

    return sherpa_onnx.OfflineRecognizer.from_paraformer(
        paraformer=str(MODEL_DIR / "model.int8.onnx"), tokens=str(MODEL_DIR / "tokens.txt"),
        num_threads=2, provider="cpu",
    )


def audio_format(data):
    # Only hand known audio containers to the decoder, never playlists or paths.
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "wav"
    if data[:4] == b"\x1a\x45\xdf\xa3":
        return "webm"
    if data[4:8] == b"ftyp":
        return "mov"
    if data.startswith(b"OggS"):
        return "ogg"
    if data.startswith(b"#!AMR"):
        return "amr"
    if data.startswith(b"fLaC"):
        return "flac"
    if data.startswith(b"ID3"):
        return "mp3"
    if len(data) >= 2 and data[0] == 255 and data[1] & 0xE0 == 0xE0:
        return "mp3" if data[1] & 6 else "aac"
    raise HTTPException(415, "无法读取这段录音，请改用手机录音机的 M4A、WAV 或 MP3 文件。")


def decode_audio(data):
    import av
    import numpy as np

    resampler = av.AudioResampler(format="flt", layout="mono", rate=SAMPLE_RATE)
    chunks = []
    size = 0
    try:
        with av.open(io.BytesIO(data), format=audio_format(data), options={"protocol_whitelist": "pipe"}) as audio:
            if not audio.streams.audio:
                raise HTTPException(422, "文件中没有声音，请重新录音。")
            for frame in audio.decode(audio=0):
                for block in resampler.resample(frame):
                    size += block.samples
                    if size > SAMPLE_RATE * MAX_SECONDS:
                        raise HTTPException(413, "录音超过 30 秒，请分成几句话再试。")
                    chunks.append(block.to_ndarray().reshape(-1))
            if chunks:
                chunks.extend(block.to_ndarray().reshape(-1) for block in resampler.resample(None))
    except (av.FFmpegError, ValueError, OverflowError) as exc:
        raise HTTPException(415, "录音格式无法读取，请重新录音或选择 M4A、WAV、MP3 文件。") from exc
    if size < SAMPLE_RATE // 4:
        raise HTTPException(422, "录音太短，请等麦克风开启后说完一句话。")
    samples = np.concatenate(chunks)
    if not np.isfinite(samples).all() or np.max(np.abs(samples)) < 0.003:
        raise HTTPException(422, "没有收到清晰的声音，请靠近麦克风再说一次。")
    return samples


def transcribe(data):
    if not recognition_lock.acquire(timeout=3):
        raise HTTPException(503, "语音识别正在处理其他录音，请稍后重试。")
    try:
        samples = decode_audio(data)
        engine = recognizer()
        stream = engine.create_stream()
        stream.accept_waveform(SAMPLE_RATE, samples)
        engine.decode_stream(stream)
        text = stream.result.text.strip()
        if not text:
            raise HTTPException(422, "没听清这句话，请再说一次。")
        return text
    except (ImportError, OSError, RuntimeError) as exc:
        raise HTTPException(503, "本机语音识别暂时不可用，请检查服务和中文语音模型。") from exc
    finally:
        recognition_lock.release()


from .contracts import Transcript, AUDIO_SCHEMA

@router.post("/api/voice/transcribe", response_model=Transcript, openapi_extra=AUDIO_SCHEMA)
async def recognize(request: Request, response: Response):
    if not installed():
        raise HTTPException(503, "请先安装本机中文语音模型。")
    if request.headers.get("content-type", "").split(";")[0] != "application/octet-stream":
        raise HTTPException(415, "请提交一段录音。")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "文件超过 8 MB，请选择更短的录音。")
        data.extend(chunk)
    response.headers.update(NO_STORE)
    return {"text": await run_in_threadpool(transcribe, data)}
