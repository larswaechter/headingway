# Evaluation

Before you trust headingway with your docs, measure it on them: write down some questions with the text that answers them, and `headingway eval` counts how often search finds it. No language model is needed.

## Write questions

Write questions in YAML or JSON. Each has **evidence**: a short piece of text, copied from your docs, that answers the question. `headingway eval` checks whether one of the top results contains it.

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

- **Someone who knows the docs adds the evidence.** headingway can't: it would take the text from its own search results, which only confirms what search already finds.
- **Copy the text, don't write an answer.** If a table says `Weight | 640 g`, use that. "The controller weighs 640 grams" is not in the docs, so no result can contain it.
- **Keep it short, but unique.** `640 g` alone may also be on another page.
- Several evidence pieces mean the answer needs all of them.
- A match ignores case, whitespace, `*`, backticks and link targets, so evidence copied from the rendered page matches the markdown.
- Questions without evidence (unanswerable, or hidden by `filters`) are counted but not scored.
- `labels` are free-form, with one value each; reports can be split by any of them.

### Collect questions

1. **Start with 30 to 50 real questions,** from support tickets, search logs or what people ask your colleagues.
2. **Without users yet,** ask two or three people who would use the app to write ten questions each, without looking at the docs. Then mark the text that answers each one.
3. **Treat [generated questions](#generate-questions) as a draft.** A model that writes a question from a passage often makes it easy to find that passage again, so edit them and don't rely on their score alone.
4. **Have someone who knows the docs check each question.** Does the marked text really answer it, and does another page answer it too?
5. **Keep adding to the set.** When search misses something in real use, add that question. A [search log](#draft-questions-from-a-search-log) shows where to look.

Cover the types of questions your users ask, for example:

- **Simple facts,** also from tables and code
- **Other words** than the docs use, or another language
- **Two pages** needed for one answer
- **An outdated page** that says something else than the current one
- **No answer** in the docs, or one this user may not see

Give each type its own label, so `--by` shows where search is weak.

### Draft questions from a search log

If your app writes a [search log](observability.md#search-log), turn its weakest searches into questions:

```sh
headingway log searches.jsonl --yaml > new.yaml
```

```yaml
# Add the text that answers each question as evidence.
# Leave it empty if the docs do not answer the question.

# asked 4x, hybrid score 0.412, found: products/hub.md#overview
- question: How heavy is the controller?
  evidence: []
```

Look up each question in your docs:

- **The docs answer it:** add that text as `evidence`, so `headingway eval` tests the question from now on.
- **They don't:** this may be a page to write. Without evidence, the question is counted but not scored.

Before you use the draft:

- **Remove personal data.** It holds what your users typed.
- **Reword the model's searches.** The `search` tool logs the model's search words, not the user's question.
- **Remove bare follow-ups,** such as "And for sensors?", or write them as complete questions.
- **Add missing filters.** The log only knows that a search had a filter, not which one. The comment says how often: `asked 4x (1x with a filter)`.

## Run the evaluation

```sh
headingway eval docs questions.yaml --embedder bge-m3 --by kind
```

```text
79 chunks, 99 questions, 8 without evidence not scored

recall@5 / MRR        questions      keyword       vector       hybrid
all                          91  0.71 / 0.63  0.98 / 0.88  0.95 / 0.87
kind: lookup                 19  1.00 / 0.93  1.00 / 0.97  1.00 / 0.97
kind: paraphrase             24  0.46 / 0.30  0.96 / 0.81  0.88 / 0.77
...
```

This is our own test set, Kalvesta, shortened. Without `--embedder`, only keyword search is measured. Add `--failures` to list the questions whose evidence was not found, with the sections search returned instead. If no chunk the question may find contains the evidence, usually because of a typo, the command warns you. Use the same embedder, chunk and reranker settings as your app; see the [CLI reference](../reference/cli.md#headingway-eval).

Each question is searched on its own, so `headingway eval` does not test [follow-up questions](context.md#follow-up-questions) in a chat.

### Run in CI

With `--min-recall`, the command exits with 1 when recall is too low, so a CI run fails when a change to your docs or settings makes search worse:

```sh
headingway eval docs questions.yaml --min-recall 0.9
```

The limit applies to hybrid search if you pass an embedder, otherwise to keyword search; `--mode` picks another one. Set it a little below your current score.

### Run from Python

```python
from headingway import Index, OpenAICompatibleEmbedder
from headingway.evaluation import evaluate_retrieval, load_cases

embedder = OpenAICompatibleEmbedder("bge-m3", base_url="http://localhost:11434/v1")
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

## Unanswerable questions

`headingway eval` measures search only. Whether your app says "the docs don't cover this" instead of guessing depends on the model, so test it with your own [model loop](model-loop.md):

1. **Write 10 to 30 questions without an answer in your docs.** The best ones come close to something the docs do say: a plan that doesn't exist, or the warranty of a part they don't mention.
2. **Ask your app, and read the answers.** A good answer says that the docs don't cover it. The [citation check](citations.md) doesn't replace reading them: a wrong answer can cite a real source.
3. **If the model guesses,** check your instructions first. `DEFAULT_INSTRUCTIONS` tells the model to say when the docs don't contain the answer; keep that sentence if you write your own.

Our own 30 questions are in [`unanswerable.yaml`](https://github.com/larswaechter/headingway/blob/main/benchmarks/kalvesta/unanswerable.yaml), and the results on the [benchmarks page](../benchmarks.md#unanswerable-questions).

## Generate questions

Writing 50 good questions by hand takes a while. The repository's [`benchmarks/generate_questions.py`](https://github.com/larswaechter/headingway/tree/main/benchmarks) generates them from your docs, following the [Hugging Face RAG evaluation cookbook](https://huggingface.co/learn/cookbook/rag_evaluation): a model writes a question and copies the evidence from a sampled chunk, a critic rates groundedness, relevance and whether the question stands on its own, and only questions rated 4 or higher on all three are kept.

```sh
# OpenAI (reads OPENAI_API_KEY)
python benchmarks/generate_questions.py docs --out questions.yaml -n 300 \
    --model gpt-5.6-luna --base-url https://api.openai.com/v1 --workers 8

# A local model in Ollama (default), or Claude Code with --backend claude-code
python benchmarks/generate_questions.py docs --out questions.yaml -n 150
```

- Generating the FastAPI and The Turing Way sets (about 300 candidates each, 260 kept) cost about $0.20 each with `gpt-5.6-luna`.
- Each question is labelled with its wording: `own` when it uses other words than the docs, `docs` when it mostly copies them. Own-wording questions are the harder and more realistic ones.
- By default the same model writes and rates the questions. Pass `--critic-model` to have another model on the same server rate them.
- An interrupted run resumes where it stopped. Rejected candidates are written to `--rejected` with the reason, so the filter can be checked.

Read and edit the generated questions before trusting the numbers, and mix them with [questions from real people](#collect-questions).

## Compare settings

[Tuning](tuning.md) lists the settings that affect search quality and shows how to compare them with `headingway eval`.

If you have the repository, [`benchmarks/questions.py`](https://github.com/larswaechter/headingway/tree/main/benchmarks) can also hold back a third of the questions for you. It needs a folder with `docs/` and `questions.yaml`. Tune only on `--split dev`, and check `--split test` once at the end:

```sh
python benchmarks/questions.py my-corpus --embedder bge-m3 --index my.sqlite --split dev
```

## Needle tests

A needle test plants invented facts at known places, different heading depths and positions in the file, and asks about them in the docs' words and in other words. It needs no hand-written questions, and shows blind spots, such as facts deep in long sections, rather than real-world quality:

```python
from headingway import Document, FolderSource, Index, TextSource
from headingway.evaluation import evaluate_retrieval, plant_needles

docs = [d for d in FolderSource("docs").documents() if isinstance(d, Document)]
needles = plant_needles(docs, repeat=3)  # 4 depths x 3 positions x 3, two questions each

index = Index(TextSource({d.name: d.text for d in needles.documents}), embedder=embedder)

report = evaluate_retrieval(index, needles.cases)
print(report.summary("wording", "depth", "position"))
```

`plant_chains()` splits a fact over two documents, which one search cannot answer: a test for agents that search again. `synthetic_haystack()` generates filler documents when you have no docs at hand.
