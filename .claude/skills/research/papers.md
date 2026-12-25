# Papers read

Most were read in large part, without appendices. The last column is our conclusion, not the paper's. Newest reading first.

| Read | Paper | For headingway |
|---|---|---|
| 2026-12-23 | [Chunking for Reliable QA](https://arxiv.org/abs/2601.14123) | Overlap brought nothing; too much context (over about 2,500 tokens) hurt an 8B model. Our overlap adds under 0.4% text, so nothing to change. Its "code" chunker did badly, but on plain Wikipedia text |
| 2026-12-23 | [Rethinking Chunk Size](https://arxiv.org/abs/2505.21700) | The best size depends on dataset and embedding model; technical docs did better with 512 to 1,024 tokens than with small chunks. Open: `chunk_size` with hybrid search |
| 2026-12-23 | [Searching for Best Practices in RAG](https://arxiv.org/abs/2407.01219) | Same hybrid formula as ours, best at a keyword weight of 0.3 to 0.5. Plain query rewriting did not help. Small, older models |
| 2026-12-23 | [RAG: A Study of Best Practices](https://arxiv.org/abs/2501.07391) | Chunk size and query expansion hardly mattered, but only tiny chunks (48 to 192 tokens) and word-overlap scores: weak evidence for us |
| 2026-12-23 | [Pi-Serini](https://arxiv.org/abs/2605.10848) | Supports separate `search` and `read` tools. Its keyword tuning is for documents of about 5,000 words, not for our short chunks |
| 2026-12-23 | [Direct Corpus Interaction](https://arxiv.org/abs/2605.05242) | `grep` and file reads beat vector search on hard research questions, at a high cost. "BM25 Wins at Scale" found the opposite on a very large collection |
| 2026-12-23 | [Retrieval Improvements Do Not Guarantee Better Answers](https://arxiv.org/abs/2603.24580) | Test answers, not only search. Related but outdated documents led to confident wrong answers (7B model) |
| 2026-12-23 | [Whose Facts Win?](https://arxiv.org/abs/2601.03746) | Several outdated pages could outvote the current one. Open: Kalvesta has only one question on this |
| 2026-12-23 | [DeepRead](https://arxiv.org/abs/2602.05014) | Supports search plus reading whole sections. Adding neighbouring paragraphs helped little: we don't merge neighbours |
| 2026-12-23 | [Test-Time Strategies](https://arxiv.org/abs/2603.12396) | Repeated results seem to tell the model to stop searching: we send them again in full |
| 2026-12-23 | [W&D](https://arxiv.org/abs/2602.07359) | Three tool calls per step were cheaper and faster in long web research. Not with our tools: up to three queries per search cost more and did not improve answers |
| 2026-12-23 | [When Should LLMs Admit Ignorance?](https://arxiv.org/abs/2512.23836) | Models make up answers when the context lacks them: keep testing unanswerable questions |
| 2026-12-23 | [A-RAG](https://arxiv.org/abs/2602.03442) | Close to our `search` and `read`. Its note instead of repeated text saved us too little to add |
| 2026-12-23 | [BM25 Wins at Scale](https://arxiv.org/abs/2607.26497) | On 512,000 documents, ranked search beat exploring raw files. Supports search as a tool |
| 2026-12-23 | [Corpus2Skill](https://arxiv.org/abs/2604.14572) | Browsing topic summaries found more on WixQA, but answers were hardly more correct, at 1.75 times the cost |
| 2026-12-23 | [NVIDIA's retrieval agent](https://arxiv.org/abs/2610.05750) | Agentic search ranks better but is far slower. Recommends several searches per step |
| 2026-12-23 | [Metadata in RAG](https://arxiv.org/abs/2601.11863) | Supports the heading path in front of each chunk |
| 2026-12-23 | [FreshStack](https://arxiv.org/abs/2504.13128) | Possible test set of real questions on technical docs. Open: license, and how much is markdown |
