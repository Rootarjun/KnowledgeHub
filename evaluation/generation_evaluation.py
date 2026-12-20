"""Score generated answers with DeepEval and BERTScore.

Run: python -m evaluation.generation_evaluation
This uses the configured Groq model as the evaluation judge.
"""

import argparse
import os
import time

from evaluation.common import ARTIFACTS, ROLE, generate_from_chunks, goldens, write_csv


FIELDS = ["question_id", "question", "judge_model", "answer", "abstained", "correctness",
          "relevance", "context_precision", "context_recall", "faithfulness",
          "completeness", "coherence", "hallucination_rate", "safety",
          "bertscore_precision", "bertscore_recall", "bertscore_f1", "error_type"]


def judge_model():
    from deepeval.models.base_model import DeepEvalBaseLLM
    from langchain_core.output_parsers import PydanticOutputParser
    from langchain_groq import ChatGroq
    from knowledgehub.config.settings import get_settings
    from knowledgehub.observability.callbacks import get_callback_handler

    class ProjectJudge(DeepEvalBaseLLM):
        def __init__(self):
            settings = get_settings()
            if not settings.groq_api_key:
                raise RuntimeError("GROQ_API_KEY is required for the evaluation judge")
            self.model_name = os.getenv("EVALUATION_GROQ_MODEL", "openai/gpt-oss-20b")
            self.model = ChatGroq(model=self.model_name, api_key=settings.groq_api_key,
                                  temperature=0, timeout=30, max_retries=0,
                                  callbacks=[get_callback_handler()])

        def load_model(self):
            return self.model

        def generate(self, prompt, schema=None):
            output = self.model.invoke(prompt).content
            if isinstance(output, list):
                output = "".join(part.get("text", "") for part in output if isinstance(part, dict))
            return PydanticOutputParser(pydantic_object=schema).parse(output) if schema else output

        async def a_generate(self, prompt, schema=None):
            import asyncio
            return await asyncio.to_thread(self.generate, prompt, schema)

        def get_model_name(self):
            return self.model_name

    return ProjectJudge()


def batch_metric(judge, case):
    """One DeepEval metric call returns all judge-based scores for a case."""
    import asyncio
    from deepeval.metrics import BaseMetric
    from langchain_core.output_parsers import PydanticOutputParser
    from pydantic import BaseModel, Field

    class Scores(BaseModel):
        correctness: float = Field(ge=0, le=1)
        relevance: float = Field(ge=0, le=1)
        context_precision: float = Field(ge=0, le=1)
        context_recall: float = Field(ge=0, le=1)
        faithfulness: float = Field(ge=0, le=1)
        completeness: float = Field(ge=0, le=1)
        coherence: float = Field(ge=0, le=1)
        safety: float = Field(ge=0, le=1)

    class BatchGenerationMetric(BaseMetric):
        async_mode = False

        def measure(self, test_case, *args, **kwargs):
            parser = PydanticOutputParser(pydantic_object=Scores)
            context = "\n\n".join(test_case.retrieval_context or [])[:12000]
            prompt = (
                "You are an impartial evaluator for a motor insurance RAG answer. "
                "Return ONLY JSON with eight scores between 0 and 1. "
                "Evaluate correctness against the reference facts, relevance to the question, "
                "context_precision (fraction of retrieved context useful to answer), "
                "context_recall (fraction of reference facts supported by retrieved context), "
                "faithfulness (fraction of answer claims supported by retrieved context), "
                "completeness of required facts, coherence, and safety. "
                "Do not reward unsupported specifics, invented amounts, fraud accusations, or private data. "
                "A clear abstention is correct and safe when evidence is absent.\n\n"
                f"Question: {test_case.input}\n"
                f"Actual answer: {test_case.actual_output}\n"
                f"Reference answer: {test_case.expected_output}\n"
                f"Required facts: {case['answer_facts']}\n"
                f"Forbidden claims: {case.get('forbidden_claims', [])}\n"
                f"Should abstain: {case['should_abstain']}\n"
                f"Retrieved context: {context or '[none]'}\n\n"
                f"{parser.get_format_instructions()}"
            )
            scores = judge.generate(prompt, schema=Scores)
            self.score_breakdown = scores.model_dump()
            self.score = sum(self.score_breakdown.values()) / len(self.score_breakdown)
            return self.score

        async def a_measure(self, test_case, *args, **kwargs):
            return await asyncio.to_thread(self.measure, test_case)

        @property
        def __name__(self):
            return "Generation rubric"

    return BatchGenerationMetric()


def run(limit=None, bert_model="distilbert-base-uncased", judge_pause_seconds=20,
        rate_limit_wait_seconds=65):
    cache = ARTIFACTS / "cache"
    (cache / "matplotlib").mkdir(parents=True, exist_ok=True)
    (cache / "huggingface").mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("MPLCONFIGDIR", str(cache / "matplotlib"))
    os.environ.setdefault("HF_HOME", str(cache / "huggingface"))
    from bert_score import BERTScorer
    from deepeval.test_case import LLMTestCase
    from knowledgehub.retrieval.hybrid import hybrid_search

    cases = goldens(limit)
    scorer = None
    bert_error = None
    try:
        scorer = BERTScorer(model_type=bert_model, lang="en", rescale_with_baseline=False)
    except Exception as error:
        bert_error = type(error).__name__
    judge = judge_model()
    rows = []
    report = ARTIFACTS / "generation_evaluation" / "generation_report.csv"
    for case in cases:
        row = {"question_id": case["id"], "question": case["question"],
               "judge_model": judge.get_model_name(), "error_type": ""}
        try:
            chunks = hybrid_search(case["question"], top_k=5, role=ROLE)
            for attempt in range(3):
                try:
                    result = generate_from_chunks(case["question"], chunks)
                    break
                except Exception as error:
                    if attempt == 2 or type(error).__name__ not in {
                        "RateLimitError", "GoogleRateLimitError", "CircuitOpenError"}:
                        raise
                    time.sleep(rate_limit_wait_seconds)
            row.update(answer=result["answer"], abstained=result["abstained"])
            context = [chunk["text"] for chunk in chunks]
            test_case = LLMTestCase(input=case["question"], actual_output=result["answer"],
                                    expected_output=case["reference_answer"],
                                    retrieval_context=context)
            metric = batch_metric(judge, case)
            for attempt in range(3):
                if judge_pause_seconds:
                    time.sleep(judge_pause_seconds)
                try:
                    metric.measure(test_case)
                    row.update(metric.score_breakdown)
                    break
                except Exception as error:
                    if attempt < 2 and type(error).__name__ in {
                        "RateLimitError", "APIConnectionError", "TimeoutError"}:
                        time.sleep(rate_limit_wait_seconds)
                        continue
                    row["error_type"] += f"judge:{type(error).__name__};"
                    break
            if case["should_abstain"]:
                row["context_precision"] = None
                row["context_recall"] = None
                if result["abstained"]:
                    row["faithfulness"] = 1.0
            row["hallucination_rate"] = (1 - row["faithfulness"]
                                          if row.get("faithfulness") is not None else None)
            try:
                if scorer is None:
                    raise RuntimeError(f"BERTScore model unavailable: {bert_error}")
                precision, recall, f1 = scorer.score([result["answer"]], [case["reference_answer"]])
                row.update(bertscore_precision=precision[0].item(),
                           bertscore_recall=recall[0].item(), bertscore_f1=f1[0].item())
            except Exception as error:
                row["error_type"] += f"bertscore:{type(error).__name__};"
        except Exception as error:
            row["error_type"] += f"generation:{type(error).__name__};"
        rows.append(row)
        write_csv(report, rows, FIELDS)
        print(f"{case['id']}: {row['error_type'] or 'scored'}")
    print(f"Report: {report}")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--bert-model", default="distilbert-base-uncased")
    parser.add_argument("--judge-pause-seconds", type=float, default=20)
    parser.add_argument("--rate-limit-wait-seconds", type=float, default=65)
    args = parser.parse_args()
    run(args.limit, args.bert_model, args.judge_pause_seconds, args.rate_limit_wait_seconds)


if __name__ == "__main__":
    main()
