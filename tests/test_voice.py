import io
import unittest
import wave
from unittest.mock import patch

import httpx

from backend._dev_reference import app
from backend._offline_fixture import in_process
from backend import voice


def recording(seconds=1, silent=False):
    data = io.BytesIO()
    with wave.open(data, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16000)
        audio.writeframes((b"\0\0" if silent else b"\x00\x10") * int(16000 * seconds))
    return data.getvalue()


class VoiceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=in_process(app)), base_url="http://test",
            headers={"Content-Type": "application/octet-stream"}))
        self.config = "/bedside/prototype/voice-config.js"
        self.url = "/api/voice/transcribe"
        self.installed = self.enterContext(patch.object(voice, "installed", return_value=True))

    async def test_config_falls_back_when_voice_model_is_missing(self):
        response = await self.client.get(self.config)
        self.assertIn(self.url, response.text)
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.installed.return_value = False
        self.assertIn("null", (await self.client.get(self.config)).text)
        self.assertEqual((await self.client.post(self.url, content=recording())).status_code, 503)

    async def test_response_only_contains_transcript(self):
        with patch.object(voice, "recognizer") as recognizer:
            stream = recognizer.return_value.create_stream.return_value
            stream.result.text = " 我今天失眠了 "
            response = await self.client.post(self.url, content=recording())
            recognizer.return_value.decode_stream.assert_called_once_with(stream)
            rate, samples = stream.accept_waveform.call_args.args
            self.assertEqual((rate, len(samples)), (16000, 16000))
        self.assertEqual(response.json(), {"text": "我今天失眠了"})
        self.assertEqual(response.headers["cache-control"], "no-store")

    async def test_invalid_or_silent_audio_does_not_reach_recognizer(self):
        with patch.object(voice, "recognizer") as recognizer:
            for content, status in [
                (b"not audio", 415), (b"RIFF1234WAVE", 415), (recording(silent=True), 422),
                (recording(0.1), 422), (recording(31), 413),
            ]:
                response = await self.client.post(self.url, content=content)
                self.assertEqual(response.status_code, status, response.text)
            with patch.object(voice, "MAX_BYTES", 100):
                response = await self.client.post(self.url, content=recording())
                self.assertEqual(response.status_code, 413)
            wrong_type = await self.client.post(self.url, content=recording(),
                                                headers={"Content-Type": "text/plain"})
            self.assertEqual(wrong_type.status_code, 415)
            recognizer.assert_not_called()

    async def test_no_transcript_or_busy_model_never_sends_an_empty_turn(self):
        with patch.object(voice, "recognizer") as recognizer:
            recognizer.return_value.create_stream.return_value.result.text = ""
            self.assertEqual((await self.client.post(self.url, content=recording())).status_code, 422)
            recognizer.side_effect = RuntimeError("unavailable")
            self.assertEqual((await self.client.post(self.url, content=recording())).status_code, 503)
            self.assertFalse(voice.recognition_lock.locked())
