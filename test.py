"""Offline regression tests. No live API calls or model downloads."""
from io import BytesIO
import os
from pathlib import Path
import unittest
from unittest.mock import patch, Mock
import wave

from langchain_core.embeddings import Embeddings
from langchain_core.runnables import RunnableLambda
from streamlit.testing.v1 import AppTest

import main
from core import extractor, summarizer, transcriber
from core.vector_store import build_vector_store
from utils.audio_processor import process_input


def upload():
    buf = BytesIO()
    with wave.open(buf, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(8000)
        audio.writeframes(bytes(16000))
    return buf


class FakeEmbeddings(Embeddings):
    def embed_documents(self, texts):
        return [[1., 0.] for _ in texts]

    def embed_query(self, text):
        return [1., 0.]


class PipelineTests(unittest.TestCase):
    def test_invalid_inputs(self):
        for value in ["https://example.org/test", "missing-test-file.mp4", BytesIO(b"bad")]:
            with self.assertRaises(ValueError), process_input(value):
                self.fail("invalid input accepted")

    @patch.dict(os.environ, {"SARVAM_API_KEY": "", "MISTRAL_API_KEY": ""})
    def test_config(self):
        for lang, key in [("english", "MISTRAL"), ("hinglish", "SARVAM")]:
            with self.assertRaisesRegex(ValueError, key):
                main.run_pipeline("missing", lang)

    @patch("main.transcribe_all", return_value="   ")
    def test_empty_and_cleanup(self, transcribe):
        with self.assertRaisesRegex(ValueError, "No speech"):
            main.run_pipeline(upload(), transcript_only=True)
        self.assertFalse(Path(transcribe.call_args.args[0][0]).parent.exists())

    @patch.dict(os.environ, {"SARVAM_API_KEY": "test"})
    @patch("core.transcriber.requests.post")
    def test_sarvam_timeout(self, post):
        post.side_effect = TimeoutError()
        with process_input(upload()) as chunks:
            with self.assertRaises(TimeoutError):
                transcriber.transcribe_all(chunks, "hinglish")
            self.assertEqual(list(Path(chunks[0]).parent.glob("*_sv_*.wav")), [])
        self.assertFalse(Path(chunks[0]).exists())

    @patch.dict(os.environ, {"SARVAM_API_KEY": "test"})
    @patch("core.transcriber.requests.post")
    def test_hinglish(self, post):
        post.return_value.json.return_value = {"transcript": "meeting"}
        self.assertEqual(main.run_pipeline(upload(), "hinglish", True)["transcript"], "meeting")
        self.assertEqual(post.call_args.kwargs["data"]["mode"], "translate")

    @patch("core.transcriber.load_model")
    def test_local(self, model):
        model.return_value.transcribe.return_value = {"text": " hello "}
        self.assertEqual(main.run_pipeline(upload(), transcript_only=True), {"transcript": "hello"})

    def test_long_meeting(self):
        text = "Project update. " * 4000
        chain = Mock()
        chain.invoke.return_value = "one"
        with patch.object(extractor, "build_chain", return_value=chain):
            self.assertEqual(extractor.extract_action_items(text), "1. one")
        self.assertGreater(chain.invoke.call_count, 1)
        self.assertTrue(all(len(c.args[0]["text"]) <= 10000 for c in chain.invoke.call_args_list))
        with patch.object(summarizer, "build_chain", return_value=chain):
            self.assertEqual(summarizer.summarize(text), "one")

    @patch("core.vector_store.get_embeddings", return_value=FakeEmbeddings())
    @patch("core.rag_engine.get_llm")
    def test_isolation_and_reload(self, llm, embeddings):
        llm.return_value = RunnableLambda(lambda prompt: prompt.to_string())
        a = build_vector_store("Alpha meeting")
        self.addCleanup(a.delete_collection)
        b = build_vector_store("Beta meeting")
        self.addCleanup(b.delete_collection)
        answer = main.ask_question(main.load_rag_chain(b), "Who?")
        self.assertIn("Beta meeting", answer)
        self.assertNotIn("Alpha meeting", answer)

    @patch.dict(os.environ, {"MISTRAL_API_KEY": "test"})
    @patch("main.transcribe_all", return_value="Friday meeting")
    @patch("core.vector_store.get_embeddings", return_value=FakeEmbeddings())
    @patch("core.summarizer.get_llm")
    @patch("core.rag_engine.get_llm")
    def test_full_pipeline(self, chat, analysis, embeddings, transcribe):
        analysis.return_value = RunnableLambda(lambda prompt: "Friday")
        chat.return_value = RunnableLambda(lambda prompt: "Friday")
        steps = []
        result = main.run_pipeline(upload(), progress=steps.append)
        self.addCleanup(result["store"].delete_collection)
        self.assertEqual(steps, ["audio", "transcript", "title", "summary", "extract", "rag"])
        self.assertEqual(result["action_items"], "1. Friday")
        self.assertEqual(main.ask_question(result["rag_chain"], "When?"), "Friday")

    @patch.dict(os.environ, {"MISTRAL_API_KEY": ""})
    @patch("main.run_pipeline")
    def test_dashboard_result(self, pipeline):
        def analyze(source, language, transcript_only, progress):
            progress("audio")
            progress("transcript")
            return {"transcript": "Friday meeting"}
        pipeline.side_effect = analyze
        app = AppTest.from_file("app.py", default_timeout=90).run()
        app.segmented_control[0].set_value("Local path").run()
        app.text_input[0].set_value("test.py")
        app.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(app.text[0].value, "Friday meeting")
        self.assertEqual(app.session_state["pipeline_steps"]["transcript"], "done")

    @patch.dict(os.environ, {"MISTRAL_API_KEY": "", "SARVAM_API_KEY": ""})
    def test_missing_services(self):
        app = AppTest.from_file("app.py", default_timeout=90).run()
        app.selectbox[0].select("Hinglish").run()
        app.selectbox[1].select("Full analysis").run()
        self.assertTrue(app.button[0].disabled)
        self.assertIn("SARVAM_API_KEY", app.warning[0].value)
        self.assertIn("MISTRAL_API_KEY", app.warning[0].value)

    def test_dashboard(self):
        app = AppTest.from_file("app.py", default_timeout=90).run()
        self.assertFalse(app.exception)
        app.button[0].click().run()
        self.assertTrue(app.error)
        app.segmented_control[0].set_value("Upload file").run()
        self.assertFalse(app.exception)
        self.assertTrue(app.get("file_uploader"))


if __name__ == "__main__":
    unittest.main()
