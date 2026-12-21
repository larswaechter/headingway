# Measuring quality

Before you trust marksift with your docs, measure it on them. `marksift.evaluation` scores retrieval against a list of questions, without a model or a judge.

## Questions

Write questions in YAML. Each has **evidence**: a short piece of text a good result must contain.

```yaml
- id: warranty
  question: How long is the warranty on the hub?
  evidence: warranty of 30 months from delivery
  labels: {kind: lookup}
- id: rate-limit
  question: How many API requests per minute can I make on the free plan, and what status code do I get above that?
  evidence:  # the answer needs both
    - API requests per minute | 60 | 600 | 3,000
    - the API answers with status 429
  labels: {kind: two-files}
- id: meal-allowance-public
  question: What is the daily meal allowance on business trips?
  filters: {audience: {not: internal}}  # as a public user would ask
  labels: {kind: filtered}               # no evidence: the answer is hidden from this user
```

- Several evidence pieces mean the answer needs all of them.
- A match ignores case, whitespace, `*`, backticks and link targets, so evidence copied from the rendered page matches the markdown.
- Questions without evidence (unanswerable, or hidden by `filters`) are listed but not scored.
- `labels` are free-form; reports can be split by any of them.

## Running it

```python
from marksift import Index
from marksift.evaluation import evaluate_retrieval, load_cases

index = Index("docs", embedder=embedder, index_path="docs.sqlite")
cases = load_cases("questions.yaml")

for mode in ["keyword", "vector", "hybrid"]:
    report = evaluate_retrieval(index, cases, k=5, mode=mode)
    print(mode, f"recall@5 {report.recall_at_k:.2f}, MRR {report.mrr:.2f}")

for kind, part in report.by("kind").items():
    print(kind, f"{part.recall_at_k:.2f}")

for result in report.failures():
    print(result.case.id, [r.chunk.section_id for r in result.results[:3]])
```

## Metrics

| Metric | Meaning |
|---|---|
| **recall@k** | Share of a question's evidence pieces found in the top k results, averaged over questions. A question needing two facts that finds one scores 0.5 |
| **hit rate** | Share of questions where all evidence was found in the top k |
| **MRR** | Mean of 1 / rank of the first result with evidence: 1.0 means always first, 0.5 second on average |

Recall says whether search brings the facts within the model's reach; MRR matters when only the top results fit the prompt.

## Generating questions

Writing 50 good questions by hand takes a while. The repository's [`benchmarks/generate_questions.py`](https://github.com/larswaechter/marksift/tree/main/benchmarks) generates them from your docs, following the [Hugging Face RAG evaluation cookbook](https://huggingface.co/learn/cookbook/rag_evaluation): a model writes a question and copies the evidence from a sampled chunk, a critic rates groundedness, relevance and whether the question stands on its own, and only questions rated 4 or higher on all three are kept. It works with a local model through Ollama, or with Claude Code.

Read a sample of the generated questions before trusting the numbers, and mix them with questions real users asked.

## Good practice

- **Keep a third of the questions aside** and tune settings only on the rest; check the held-back third once at the end.
- **Include hard questions:** paraphrases, questions needing two documents, questions in another language, and questions the docs cannot answer.
- **Use your search log:** the [weakest searches](observability.md#search-log) of real users make good test questions.
