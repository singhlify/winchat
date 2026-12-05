# Evaluation report

Generated 2026-12-05 by `uv run python -m winchat_api.evals.report`.

Model `openai/gpt-oss-120b`, judged by `qwen/qwen3.8-27b`, reranker `cohere`.

### Aggregate (26 cases)

| metric | estimate | passed/total | 95% interval |
|---|---|---|---|
| deterministic checks | 100.0% | 26/26 | 87.1% to 100.0% |
| retrieval recall | 100.0% | 18/18 | 82.4% to 100.0% |
| refusal accuracy | 100.0% | 5/5 | 56.6% to 100.0% (n too small to be informative) |
| faithfulness | 100.0% | 26/26 | 87.1% to 100.0% |
| correctness | 100.0% | 26/26 | 87.1% to 100.0% |

### adversarial (4 cases)

| metric | estimate | passed/total | 95% interval |
|---|---|---|---|
| deterministic checks | 100.0% | 4/4 | 51.0% to 100.0% (n too small to be informative) |
| retrieval recall | 100.0% | 1/1 | 20.7% to 100.0% (n too small to be informative) |
| faithfulness | 100.0% | 4/4 | 51.0% to 100.0% (n too small to be informative) |
| correctness | 100.0% | 4/4 | 51.0% to 100.0% (n too small to be informative) |

### answerable (17 cases)

| metric | estimate | passed/total | 95% interval |
|---|---|---|---|
| deterministic checks | 100.0% | 17/17 | 81.6% to 100.0% |
| retrieval recall | 100.0% | 17/17 | 81.6% to 100.0% |
| faithfulness | 100.0% | 17/17 | 81.6% to 100.0% |
| correctness | 100.0% | 17/17 | 81.6% to 100.0% |

### refusal (5 cases)

| metric | estimate | passed/total | 95% interval |
|---|---|---|---|
| deterministic checks | 100.0% | 5/5 | 56.6% to 100.0% (n too small to be informative) |
| refusal accuracy | 100.0% | 5/5 | 56.6% to 100.0% (n too small to be informative) |
| faithfulness | 100.0% | 5/5 | 56.6% to 100.0% (n too small to be informative) |
| correctness | 100.0% | 5/5 | 56.6% to 100.0% (n too small to be informative) |

Mean reciprocal rank is 0.847. It is a mean of per-case ranks rather than a proportion, so no binomial interval applies to it.
