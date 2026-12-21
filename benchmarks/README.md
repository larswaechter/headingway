# Benchmarks

Scripts that measure retrieval and answer quality. They pin their settings, so results can be reproduced.

| Script | Measures | Needs a model |
|---|---|---|
| `needle.py` | Finding planted facts by heading depth, position, question wording, and across two files | No |

```sh
python benchmarks/needle.py --sizes 10 100 1000
```

The needle test uses invented facts in generated markdown, so results show blind spots and regressions, not real-world quality. Real questions over real docs come next.
