"""Offline unit tests for strict SSE stream parsing in benchmarks/eval_t7.py."""

from __future__ import annotations

import json
import unittest

from benchmarks.eval_t7 import _parse_sse_stream


class TestEvalT7SSE(unittest.TestCase):
    def test_valid_sse_stream(self) -> None:
        lines = [
            f"data: {json.dumps({'id': 'req-1', 'model': 'm1', 'choices': [{'delta': {'content': 'Hello '}}]})}\n".encode(),
            f"data: {json.dumps({'choices': [{'delta': {'content': 'world'}, 'finish_reason': 'stop'}]})}\n".encode(),
            f"data: {json.dumps({'usage': {'prompt_tokens': 10, 'completion_tokens': 2, 'total_tokens': 12}})}\n".encode(),
            b"data: [DONE]\n",
        ]
        data, err = _parse_sse_stream(lines, "fallback")
        self.assertIsNone(err)
        assert data is not None
        self.assertEqual(data["model"], "m1")
        self.assertEqual(data["id"], "req-1")
        self.assertEqual(data["choices"][0]["message"]["content"], "Hello world")
        self.assertEqual(data["choices"][0]["finish_reason"], "stop")
        self.assertEqual(data["usage"]["total_tokens"], 12)

    def test_sse_error_event_rejected(self) -> None:
        lines = [
            f"data: {json.dumps({'error': {'message': 'rate limited'}})}\n".encode(),
            b"data: [DONE]\n",
        ]
        data, err = _parse_sse_stream(lines, "m1")
        self.assertIsNone(data)
        self.assertIsNotNone(err)
        self.assertIn("rate limited", err or "")

    def test_malformed_json_chunk_rejected(self) -> None:
        lines = [
            b"data: {not valid json\n",
            b"data: [DONE]\n",
        ]
        data, err = _parse_sse_stream(lines, "m1")
        self.assertIsNone(data)
        self.assertIsNotNone(err)
        self.assertIn("Malformed SSE JSON", err or "")

    def test_premature_eof_rejected(self) -> None:
        lines = [
            f"data: {json.dumps({'choices': [{'delta': {'content': 'partial'}}]})}\n".encode(),
        ]
        data, err = _parse_sse_stream(lines, "m1")
        self.assertIsNone(data)
        self.assertIsNotNone(err)
        self.assertIn("Premature SSE EOF", err or "")


if __name__ == "__main__":
    unittest.main()
