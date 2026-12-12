# Historical localization experiment

## Protocol

Run from the repository root with Python 3.12, Git, curl and DuckDB (tested with 2.0.1). No API calls to language models. The runner downloads a pinned [Verified snapshot](https://huggingface.co/datasets/princeton-nlp/SWE-bench_Verified/tree/c104f840cc67f8b6eec6f759ebc8b2693d585d4a) and archives from GitHub at each base commit. It checks the Parquet SHA-256 and archive prefix, then reads Python files directly from each zip. No target installation, checkout or test execution is required.

```sh
python -m pip install duckdb
python -m benchmark.run --cache .cache --out benchmark/results.json
```

We selected five small Python projects for inexpensive CPU replay and kept **all** their issues. These 40 tasks are an exploratory development slice of 500, not an independent test set. Sampling by repository underrepresents large projects. Task descriptions may already mention the answer path. Only the issue and pre-fix code are retrieval inputs. Gold is parsed from the patch after ranking. Results store relative paths and ranks, without issue bodies or source.

|Project|Tasks|BM25 Hit@5|RepoPin Hit@5|RepoPin Span@5|
|---|---:|---:|---:|---:|
|pytest|19|13|17|9|
|pylint|10|7|9|6|
|requests|8|7|8|6|
|seaborn|2|2|2|1|
|flask|1|0|1|0|

- **Hit@k** counts tasks where any top-k path matches an old-side Python path in the human patch. An incomplete multi-file match counts. **MRR@5** averages the reciprocal first hit rank or zero on misses.
- **Span@5** requires at least one exported range to intersect a changed old-side line or insertion anchor. It is an approximation. Pure insertions use the preceding line (minimum 1), new files and non-Python files are ignored. A real fix can use different lines and supporting evidence can remain unchanged.
- **bm25** uses raw source and path tokens with identifier decomposition, k1=1.5 and b=0.55. **prior** discounts likely tests, examples and vendor paths unless named. **local** adds path terms, explicit names, definitions and traceback lines. **score** adds one-hop support for uniquely named definitions imported by high-ranked files. This is a heuristic name graph, not complete Python import resolution.
- All variants use the same bounded window extractor, including traceback centers. Top 5, one contiguous window per file, at most 6,000 Markdown characters total. Mean exported size is 5,878.0 characters for BM25 and 5,904.9 for the default. No estimates of actual model tokens or latency.

## What changed

Against BM25, the default gained eight file hits and lost zero at k=5. Only three of these gains led to additional location hits. Relative to local ranking, import expansion recovered pylint-6528 and pytest-6197 but demoted the correct top result for pylint-7277. These are paired observations, not evidence of general superiority across repositories.

|Example|Observation|Next check|
|---|---|---|
|psf__requests-2317|BM25 missed the file. The report explicitly names sessions.py. Structured ranking returned it first and covered the change.|Mask explicit paths and repeat, separating easy and ambiguous queries.|
|pallets__flask-5014|The correct file rose to rank 2, but the selected range missed the edit.|Compare several short, non-overlapping windows against the current single window.|
|pytest-dev__pytest-5787|Both methods missed reports.py. A low-information test example ranked first.|Measure length normalization and test-path false positives.|
|pylint-dev__pylint-7277|The graph boosted run.py over the modified __init__.py.|Limit graph influence on confident first choices, then validate on unseen projects.|

A downstream experiment should hold the coding agent, inference budget and task set fixed, compare against plain grep and no retrieval, and measure tests passed, total tokens and time. No downstream resolution claims are made here.
