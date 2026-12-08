import base64
import pathlib
import tempfile
import unittest
from unittest import mock

import generate_narration as gn


class GenerateNarrationTest(unittest.TestCase):
    def test_write_audio_pcm_uses_ffmpeg(self):
        pcm = b"\x00\x01" * 10
        inline = {
            "mimeType": "audio/L16;codec=pcm;rate=24000",
            "data": base64.b64encode(pcm).decode(),
        }
        with tempfile.TemporaryDirectory() as tmp:
            target = pathlib.Path(tmp) / "narration.mp3"
            with mock.patch.object(gn.subprocess, "run") as run:
                gn.write_audio(inline, target)
            args = run.call_args[0][0]
            self.assertIn("s16le", args)
            self.assertIn("24000", args)
            self.assertIn(str(target), args)
            self.assertFalse(target.with_suffix(".pcm").exists())

    def test_write_audio_mp3_direct(self):
        payload = b"ID3fake"
        inline = {"mimeType": "audio/mpeg", "data": base64.b64encode(payload).decode()}
        with tempfile.TemporaryDirectory() as tmp:
            target = pathlib.Path(tmp) / "narration.mp3"
            with mock.patch.object(gn.subprocess, "run") as run:
                gn.write_audio(inline, target)
            self.assertEqual(target.read_bytes(), payload)
            run.assert_not_called()

    def test_gemini_payload_uses_audio_modality_and_voice(self):
        class Response:
            status_code = 200

            def json(self):
                return {
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "inlineData": {
                                            "mimeType": "audio/L16;codec=pcm;rate=24000",
                                            "data": "AAAA",
                                        }
                                    }
                                ]
                            }
                        }
                    ]
                }

        with tempfile.TemporaryDirectory() as tmp:
            target = pathlib.Path(tmp) / "narration.mp3"
            with (
                mock.patch.object(gn, "KEY", "test-key"),
                mock.patch.object(gn.requests, "post", return_value=Response()) as post,
                mock.patch.object(gn, "write_audio") as write_audio,
            ):
                gn.gemini_tts("Hello", target)
            payload = post.call_args.kwargs["json"]
            self.assertEqual(payload["generationConfig"]["responseModalities"], ["AUDIO"])
            self.assertEqual(
                payload["generationConfig"]["speechConfig"]["voiceConfig"][
                    "prebuiltVoiceConfig"
                ]["voiceName"],
                gn.VOICE,
            )
            self.assertIn("Hello", payload["contents"][0]["parts"][0]["text"])
            write_audio.assert_called_once()

    def test_gemini_requires_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(gn, "KEY", ""):
                with self.assertRaises(RuntimeError):
                    gn.gemini_tts("Hello", pathlib.Path(tmp) / "x.mp3")

    def test_split_text_respects_limit(self):
        text = ("A sentence with several words. " * 100).strip()
        chunks = gn.split_text(text, 200)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk) <= 200 for chunk in chunks))
        self.assertIn("A sentence", chunks[0])

    def test_gemini_tts_chunked_concatenates(self):
        text = ("This is a sentence. " * 400).strip()
        with tempfile.TemporaryDirectory() as tmp:
            target = pathlib.Path(tmp) / "narration.mp3"
            with (
                mock.patch.object(gn, "gemini_tts") as tts,
                mock.patch.object(gn, "concat_audio") as concat,
            ):
                count = gn.gemini_tts_chunked(text, target, "model")
            self.assertGreater(count, 1)
            self.assertEqual(tts.call_count, count)
            concat.assert_called_once()

    def test_main_falls_back_to_espeak(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            out = root / "output"
            public = root / "remotion" / "public"
            out.mkdir(parents=True)
            (out / "narration-landscape.txt").write_text("Landscape")
            (out / "narration-vertical.txt").write_text("Vertical")

            def fake_espeak(text_path, target):
                target.write_bytes(b"audio")

            with (
                mock.patch.object(gn, "ROOT", root),
                mock.patch.object(gn, "OUT", out),
                mock.patch.object(gn, "PUBLIC", public),
                mock.patch.object(gn, "gemini_tts", side_effect=RuntimeError("no key")),
                mock.patch.object(gn, "espeak_tts", side_effect=fake_espeak) as fallback,
            ):
                gn.main()

            self.assertEqual(fallback.call_count, 2)
            self.assertTrue((public / "narration-landscape.mp3").exists())
            self.assertTrue((public / "narration-vertical.mp3").exists())


if __name__ == "__main__":
    unittest.main()
