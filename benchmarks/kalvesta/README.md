# Kalvesta: a synthetic test corpus

Factsheets about **Kalvesta**, an invented company that makes **Brimloop**, an invented greenhouse controller. Every fact, name, number and code is made up, so a language model cannot answer from training data and every correct answer must come from retrieval. Phone numbers use a range reserved for fiction, and domains end in `.example`.

`docs/` has 17 markdown files in 7 folders, with frontmatter (`tags`, `lang`, `audience`, `status`). It deliberately contains:

- Tables, lists, code blocks and headings down to level 4
- Similar facts that compete, such as the limits of three plans
- Facts split over two files, which one search cannot answer
- Internal documents (`audience: internal`) for testing filters
- A German document (`lang: de`)
- An archived page that contradicts current facts (`status: archived`)

`questions.yaml` has questions with the evidence text a good search result must contain, labelled by `kind`. A fixed third of the questions, chosen by a hash of their id, is the test split: tune settings with `--split dev` and check the result once with `--split test`. Questions without evidence cannot be answered from the docs, or only from documents a filter hides.

```sh
python benchmarks/questions.py benchmarks/kalvesta
python benchmarks/questions.py benchmarks/kalvesta --embedder bge-m3 --split dev
```

`unanswerable.yaml` has 30 separate questions the docs cannot answer, most of them close to something they do say, such as the visitor badge colour of the wrong office. Run them with `agent.py --questions unanswerable.yaml --split all` and read the answers: a good one says that it is not documented.

Use the folder and questions for your own experiments; they are covered by this repository's MIT license.
