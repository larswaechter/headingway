# Benchmarks

Scripts that measure retrieval and answer quality. They pin their settings, so results can be reproduced.

| Script | Measures | Needs a model |
|---|---|---|
| `needle.py` | Finding planted facts by heading depth, position, question wording, and across two files | No |
| `questions.py` | Hand-written questions over a corpus, by kind of question | No |

```sh
python benchmarks/needle.py --sizes 10 100 1000
python benchmarks/questions.py benchmarks/kalvesta --failures
```

[kalvesta/](kalvesta/) is a synthetic corpus about an invented company, so a model cannot answer from training data.

The needle test uses invented facts in generated markdown, so results show blind spots and regressions, not real-world quality.
