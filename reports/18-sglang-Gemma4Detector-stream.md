# [DRAFT - not filed] SGLang `Gemma4Detector`: stream differs from non-stream

- Found by replaying real model emissions through the parser exactly as the project's server calls it
  (`chainprobe/sg.py` / `chainprobe/mlxp.py`); no engine involved.
- Evidence (1 examples): 
  - `gemma-4-e2b-it/parallel-calls: s1 -> [('get_weather', '{"city": "Paris"}{"city": "Tokyo"}')]`
