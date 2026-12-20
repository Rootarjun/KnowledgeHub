import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from evaluation import rag_evaluation as rag
from evaluation.performance_evaluation import percentile
from evaluation import performance_evaluation as perf
from evaluation import generation_evaluation as gen


class EvaluationRunnerTests(unittest.TestCase):
    def test_rank_metrics_and_best_algorithm(self):
        case = {"id": "QX", "question": "test", "expected_sources": ["A", "B"],
                "relevance_grades": {"A": 2, "B": 2}, "should_abstain": False}
        chunks = lambda ids: [{"chunk_id": f"chunk-{source}",
                               "metadata": {"document_id": source}, "text": source} for source in ids]
        methods = {"good": lambda q, k: chunks(["A", "B"]),
                   "bad": lambda q, k: chunks(["X"])}
        def answer(question, retrieved):
            cited = [chunk["chunk_id"] for chunk in retrieved if chunk["metadata"]["document_id"] in {"A", "B"}]
            return {"citations": cited, "abstained": not cited}

        with tempfile.TemporaryDirectory() as directory, \
             patch.object(rag, "ARTIFACTS", Path(directory)), \
             patch.object(rag, "goldens", return_value=[case]), \
             patch.object(rag, "search_methods", return_value=methods), \
             patch.object(rag, "generate_from_chunks", side_effect=answer):
            rows, ranking = rag.run(k=2)
            self.assertEqual(ranking[0]["algorithm"], "good")
            self.assertEqual(rows[0]["precision_at_k"], 1.0)
            self.assertEqual(rows[0]["citation_accuracy"], 1.0)
            self.assertEqual(rows[1]["abstention_accuracy"], 0.0)
            self.assertTrue((Path(directory) / "rag_evaluation" / "retrieval_report.csv").exists())

    def test_unanswerable_and_percentiles(self):
        case = {"expected_sources": [], "relevance_grades": {}}
        self.assertIsNone(rag.retrieval_scores([], case, 5)["precision_at_k"])
        self.assertIsNone(rag.citation_accuracy([], [], set(), True, True))
        self.assertEqual(percentile([1, 2, 3, 4, 5], 90), 4.6)

    def test_performance_report_for_stream(self):
        def stream(*args, **kwargs):
            yield "token", {"text": "answer"}
            yield "result", {"answer": "answer", "abstained": False}

        with tempfile.TemporaryDirectory() as directory, \
             patch.object(perf, "ARTIFACTS", Path(directory)), \
             patch.object(perf, "LOG_PATH", Path(directory) / "missing.jsonl"), \
             patch.object(perf, "goldens", return_value=[{"id": "QX", "question": "test"}]), \
             patch("knowledgehub.rag.streaming.answer_question_stream", side_effect=stream):
            rows, summary = perf.run()
            self.assertEqual(rows[0]["success_rate"], 1.0)
            self.assertIsNotNone(rows[0]["ttft_ms"])
            self.assertEqual(summary[0]["latency_p99_ms"], rows[0]["latency_ms"])
            self.assertTrue((Path(directory) / "performance_evaluation" / "performance_report.csv").exists())
            self.assertTrue((Path(directory) / "performance_evaluation" / "summary.csv").exists())

    def test_generation_report_with_mock_judge(self):
        class FakeScorer:
            def __init__(self, **kwargs):
                pass

            def score(self, actual, reference):
                class Value:
                    def item(self):
                        return 0.9
                return [[Value()], [Value()], [Value()]]

        class FakeMetric:
            score = 0.8
            score_breakdown = {"correctness": 0.8, "faithfulness": 0.8}

            def measure(self, test_case):
                pass

        case = {"id": "QX", "question": "test", "reference_answer": "answer",
                "should_abstain": True, "forbidden_claims": []}
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(gen, "ARTIFACTS", Path(directory)), \
             patch.object(gen, "goldens", return_value=[case]), \
             patch.object(gen, "judge_model", return_value=type("Judge", (), {"get_model_name": lambda self: "groq-test"})()), \
             patch.object(gen, "batch_metric", return_value=FakeMetric()), \
             patch.object(gen, "generate_from_chunks", return_value={"answer": "answer", "abstained": True}), \
             patch("bert_score.BERTScorer", FakeScorer), \
             patch("knowledgehub.retrieval.hybrid.hybrid_search", return_value=[]):
            rows = gen.run(judge_pause_seconds=0)
            self.assertEqual(rows[0]["correctness"], 0.8)
            self.assertEqual(rows[0]["bertscore_f1"], 0.9)
            self.assertTrue((Path(directory) / "generation_evaluation" / "generation_report.csv").exists())

    def test_batch_deepeval_metric_returns_all_scores(self):
        from deepeval.test_case import LLMTestCase

        class FakeJudge:
            def generate(self, prompt, schema):
                self_prompt = prompt
                self.assertIn("Required facts", self_prompt)
                return schema(**{name: 0.75 for name in schema.model_fields})

        judge = FakeJudge()
        judge.assertIn = self.assertIn
        metric = gen.batch_metric(judge, {"answer_facts": ["fact"],
                                          "forbidden_claims": [], "should_abstain": False})
        score = metric.measure(LLMTestCase(input="question", actual_output="answer",
                                           expected_output="answer", retrieval_context=["fact"]))
        self.assertEqual(score, 0.75)
        self.assertEqual(len(metric.score_breakdown), 8)


if __name__ == "__main__":
    unittest.main()
