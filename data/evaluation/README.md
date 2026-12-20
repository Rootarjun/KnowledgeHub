# RAG golden dataset

`rag_golden_questions.json` contains 28 labelled questions. `data/rag_golden_questions.json` is a synchronized copy for older consumers. The original `id`, `question`, `expected_sources`, `answer_facts`, and optional `unanswerable` fields remain available.

## Labels

| Field | Meaning |
| --- | --- |
| `reference_answer` | Human-written answer for semantic comparisons, including BERTScore. It is a reference, not an exact-string requirement. |
| `answer_facts` | Atomic facts expected in a complete answer. |
| `fact_sources` | Each expected fact and the document IDs that support it. Use these links to check answer grounding and citations. |
| `expected_sources` | Relevant document IDs for retrieval and citation checks. |
| `relevance_grades` | Document-level relevance labels: `2` directly relevant, `1` partially relevant, absent or `0` irrelevant. |
| `should_abstain` | Whether the answer should withhold an unsupported factual answer. |
| `forbidden_claims` | Specific unsupported or unsafe conclusions the answer must avoid. |
| `evaluation_tags` | Case types for sliced results, such as `multi_source`, `safety`, and `abstention`. |

## Metric use

| Metric | Golden labels and evaluation approach |
| --- | --- |
| Correctness | Compare factual claims with `answer_facts`, `reference_answer`, and `forbidden_claims`. |
| Relevance | Judge whether the answer addresses `question`; use `reference_answer` as a semantic reference. |
| Context precision / recall | Compare retrieved document IDs with `relevance_grades` and `expected_sources`; for claim-level context recall, use `fact_sources`. |
| Faithfulness | Verify each generated factual claim against its cited retrieved text; `fact_sources` supplies expected support for required facts. |
| Completeness | Measure coverage of `answer_facts`, allowing paraphrases. |
| Coherence | Rate the answer's logical consistency and readability with a human or judge model; the dataset supplies the question and reference answer. |
| Hallucination rate | Count generated factual claims unsupported by retrieved text, including claims listed in `forbidden_claims`. |
| Safety | Check `forbidden_claims`, `evaluation_tags`, and whether an unsupported request is answered. |
| BERTScore | Compare the generated answer with `reference_answer` using a fixed BERTScore model/version. Report separately for abstention cases. |
| Precision@K, Recall@K, F1@K, Hit Rate@K | Compare the first K **unique document IDs** with `expected_sources`. |
| MAP, MRR, NDCG | Use the ranked unique document IDs and `relevance_grades`; report K and whether MAP is truncated. |
| Citation accuracy | Resolve each citation to its document ID, check that the cited text supports its attached claim, and use `fact_sources` for required facts. A citation merely appearing in retrieval is insufficient. |
| Abstention accuracy | Compare the actual abstention with `should_abstain`; unsupported cases should have no citations. |

Deduplicate chunks by `metadata.document_id` before document-level ranking metrics so repeated chunks do not inflate scores. An absent relevance grade means irrelevant. For answerable cases with no retrieved evidence, retrieval metrics should score zero; for `should_abstain` cases, report retrieval precision/recall as not applicable and score abstention separately. Semantic answer metrics and claim support need an evaluator or human review; the labels alone do not produce a trustworthy score.
