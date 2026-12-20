# Evaluation runners

Run from the repository root with the virtual environment active and `PYTHONPATH=src;.` on Windows PowerShell:

```powershell
$env:PYTHONPATH = 'src;.'
python -m evaluation.rag_evaluation --k 5
python -m evaluation.generation_evaluation
python -m evaluation.performance_evaluation
```

All commands use the complete `data/evaluation/rag_golden_questions.json` dataset by default. Use `--limit 2` for a short smoke run. The retrieval runner also accepts `--skip-generation` to score retrieval without citation and abstention calls. Answer generation remains Gemini-first with Groq fallback; DeepEval uses Groq directly as the judge.

| Runner | Per-question CSV | Aggregate CSV |
| --- | --- | --- |
| `rag_evaluation` | `artifacts/rag_evaluation/retrieval_report.csv` (one row per algorithm and question) | `artifacts/rag_evaluation/algorithm_summary.csv` |
| `generation_evaluation` | `artifacts/generation_evaluation/generation_report.csv` | — |
| `performance_evaluation` | `artifacts/performance_evaluation/performance_report.csv` | `artifacts/performance_evaluation/summary.csv` |

RAG scores use the first K **unique document IDs**. Per-question `ap_at_k` is average precision; `map_at_k` in the algorithm summary is its mean over answerable questions. NDCG uses the dataset's relevance grades. The combined score is the unweighted mean of available normalized RAG, citation and abstention scores. Retrieval metrics are not applicable to unanswerable questions. Citation accuracy checks whether cited chunk IDs belong to relevant documents; it is a document-level proxy and does not establish that every sentence is supported. The best algorithm is the one with the highest mean combined score across all questions.

Generation uses one custom DeepEval rubric metric with Groq as the judge per question. It measures correctness, answer relevance, context precision and recall, faithfulness, completeness, coherence and safety on a 0–1 scale. These are rubric scores from one judge response, not DeepEval's separate built-in metric implementations. `hallucination_rate` is `1 - faithfulness` for answerable cases with retrieved context. BERTScore compares the generated answer to the human reference answer with `distilbert-base-uncased`; its weights download on first use into `artifacts/cache`. Missing or failed metrics remain blank and their error types appear in `error_type`.

Performance uses the application's streaming answer path. `latency_ms` covers the whole request; `ttft_ms` is time to the first **visible answer fragment**; `tpot_ms` is mean time between visible fragments. These fragments are not guaranteed to be provider tokenizer tokens. Input and output token counts come from provider usage metadata when available and remain blank otherwise. Throughput uses output tokens divided by end-to-end latency. Retry, timeout and fallback rates are per-request indicators. Abstentions without an operational failure count as successful requests. P90, P95 and P99 latency appear in the aggregate report. Cost is omitted because the models are currently free to this project.

The judge defaults to `openai/gpt-oss-20b` and can be changed with `EVALUATION_GROQ_MODEL`; the `judge_model` CSV column records the choice.
