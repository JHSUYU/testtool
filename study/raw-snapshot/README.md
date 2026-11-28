# Raw study data (snapshot)

The `raw` entries under `study/v2-vllm-population/`, `study/v3/` and `study/v4/` are symbolic links to a data disk on
the node where the study was run. Their contents are archived here so that the study does not depend on that disk:

- `study-v3-v4-raw.tar.gz` — `/bulk/agent-serving/study/raw` (issues fetched for v3 and v4, fix commits, sampling frame; snapshot of 2026-11-25)
- `study-v2-raw.tar.gz` — `/bulk/agent-serving/issues2/raw` (the earlier vLLM population study)

The issues are public GitHub issues; fetching them again gives a different population, since trackers keep growing.
To use: extract an archive and point the `raw` link (or the path arguments of the scripts in `study/`) at the result.
