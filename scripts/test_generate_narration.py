import base64
import json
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

    def test_write_audio_mp3_is_resampled(self):
        payload = b"ID3fake"
        inline = {"mimeType": "audio/mpeg", "data": base64.b64encode(payload).decode()}
        with tempfile.TemporaryDirectory() as tmp:
            target = pathlib.Path(tmp) / "narration.mp3"
            with mock.patch.object(gn.subprocess, "run") as run:
                gn.write_audio(inline, target)
            args = run.call_args[0][0]
            self.assertIn("-ar", args)
            self.assertIn("48000", args)
            self.assertIn(str(target), args)
            run.assert_called_once()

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

    def test_gemini_38_puts_style_in_metadata_not_transcript(self):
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
                                            "mimeType": "audio/wav",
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
                mock.patch.object(gn, "write_audio"),
            ):
                gn.gemini_tts("Hello", target, "gemini-3.8-flash-tts")
            part = post.call_args.kwargs["json"]["contents"][0]["parts"][0]
            self.assertEqual(part["text"], "Hello")
            self.assertEqual(part["speechMetadata"]["style"], gn.STYLE_METADATA)

    def test_gemini_25_keeps_style_in_transcript(self):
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
                                            "mimeType": "audio/L16",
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
                mock.patch.object(gn, "write_audio"),
            ):
                gn.gemini_tts("Hello", target, "gemini-2.5-pro-preview-tts")
            text = post.call_args.kwargs["json"]["contents"][0]["parts"][0]["text"]
            self.assertIn(gn.STYLE, text)
            self.assertIn("Hello", text)

    def test_gemini_retries_when_response_has_no_audio(self):
        class Response:
            status_code = 200

            def __init__(self, payload):
                self.payload = payload

            def json(self):
                return self.payload

        empty = Response({"candidates": [{"finishReason": "OTHER"}]})
        audio = Response(
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "inlineData": {
                                        "mimeType": "audio/mpeg",
                                        "data": "AAAA",
                                    }
                                }
                            ]
                        }
                    }
                ]
            }
        )
        with tempfile.TemporaryDirectory() as tmp:
            target = pathlib.Path(tmp) / "narration.mp3"
            with (
                mock.patch.object(gn, "KEY", "test-key"),
                mock.patch.object(gn, "GEMINI_TTS_DELAY", 0),
                mock.patch.object(gn.requests, "post", side_effect=[empty, audio]) as post,
                mock.patch.object(gn, "write_audio") as write_audio,
                mock.patch.object(gn.time, "sleep"),
            ):
                gn.gemini_tts("Hello", target)
        self.assertEqual(post.call_count, 2)
        write_audio.assert_called_once()

    def test_group_segments_splits_by_size(self):
        segments = [{"text": str(index)} for index in range(5)]
        self.assertEqual(
            [[item["text"] for item in group] for group in gn.group_segments(segments, 2)],
            [["0", "1"], ["2", "3"], ["4"]],
        )

    def test_silence_intervals_parses_ffmpeg_output(self):
        result = mock.Mock()
        result.stderr = (
            "[silencedetect @ 0x1] silence_start: 1.25\n"
            "[silencedetect @ 0x1] silence_end: 1.75 | silence_duration: 0.5\n"
        )
        with mock.patch.object(gn.subprocess, "run", return_value=result):
            self.assertEqual(gn.silence_intervals("unused"), [(1.25, 1.75, 0.5)])

    def test_segment_durations_uses_detected_silences(self):
        group = [{"text": "one"}, {"text": "two"}]
        with mock.patch.object(gn, "silence_intervals", return_value=[(2.0, 2.5, 0.5)]):
            self.assertEqual(gn.segment_durations("unused", group, 5.0), [2.25, 2.75])

    def test_segment_durations_falls_back_to_word_counts(self):
        group = [{"text": "one"}, {"text": "two two"}]
        with mock.patch.object(gn, "silence_intervals", return_value=[]):
            self.assertEqual(gn.segment_durations("unused", group, 3.0), [1.0, 2.0])

    def test_gemini_requires_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(gn, "KEY", ""):
                with self.assertRaises(RuntimeError):
                    gn.gemini_tts("Hello", pathlib.Path(tmp) / "x.mp3")

    def test_narration_providers_are_gemini_only(self):
        with mock.patch.object(gn, "KEY", "test-key"):
            providers = list(gn.narration_providers())
        self.assertTrue(providers)
        self.assertTrue(all(kind == "gemini" for kind, _ in providers))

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

    def test_pace_tempo_slows_fast_chunks(self):
        self.assertLess(gn.pace_tempo(180, 60), 1.0)
        self.assertGreater(gn.pace_tempo(120, 60), 1.0)
        self.assertEqual(gn.pace_tempo(gn.TARGET_WPM, 60), 1.0)
        self.assertGreaterEqual(gn.pace_tempo(300, 60), gn.TEMPO_MIN)
        self.assertLessEqual(gn.pace_tempo(30, 60), gn.TEMPO_MAX)

    def test_segment_pace_varies_around_the_newsreader_target(self):
        self.assertLess(gn.segment_wpm("intro"), gn.segment_wpm("story"))
        self.assertLess(gn.segment_wpm("outro"), gn.segment_wpm("story"))
        self.assertGreater(gn.segment_wpm("story"), gn.TARGET_WPM)

    def test_load_segments_reads_pipeline_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp)
            (out / "narration-segments-landscape.json").write_text(
                json.dumps(
                    [
                        {"kind": "intro", "index": None, "text": "Intro"},
                        {"kind": "story", "index": 0, "text": "Story"},
                        {"kind": "outro", "index": None, "text": "Outro"},
                    ]
                )
            )
            with mock.patch.object(gn, "OUT", out):
                segments = gn.load_segments("landscape", "Fallback")
        self.assertEqual([s["text"] for s in segments], ["Intro", "Story", "Outro"])

    def test_render_segment_uses_requested_provider(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = pathlib.Path(tmp) / "segment.mp3"
            with (
                mock.patch.object(gn, "gemini_tts") as gemini,
                mock.patch.object(gn, "normalize_pace"),
            ):
                used = gn.render_segment(
                    "A short segment.",
                    target,
                    ("gemini", "gemini-2.5-flash-preview-tts"),
                )
        self.assertEqual(used, (1, ["gemini/gemini-2.5-flash-preview-tts"]))
        gemini.assert_called_once()

    def test_main_requires_a_working_tts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            out = root / "output"
            public = root / "remotion" / "public"
            out.mkdir(parents=True)
            (out / "narration-landscape.txt").write_text("Landscape")
            (out / "narration-vertical.txt").write_text("Vertical")

            with (
                mock.patch.object(gn, "ROOT", root),
                mock.patch.object(gn, "OUT", out),
                mock.patch.object(gn, "PUBLIC", public),
                mock.patch.object(gn, "KEY", ""),
                mock.patch("builtins.print"),
            ):
                with self.assertRaises(SystemExit):
                    gn.main()

            self.assertFalse((public / "narration-landscape.mp3").exists())
            self.assertFalse((public / "narration-vertical.mp3").exists())


if __name__ == "__main__":
    unittest.main()
