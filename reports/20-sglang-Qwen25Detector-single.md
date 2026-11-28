# [DRAFT - not filed] SGLang `Qwen25Detector`: single call (chunking)

- Found by replaying real model emissions through the parser exactly as the project's server calls it
  (`chainprobe/sg.py` / `chainprobe/mlxp.py`); no engine involved.
- Evidence (3 examples): 
  - `Qwen2.5-0.5B-Instruct/plain-call: sall -> [('get_weather', '')]`
  - `Qwen2.5-0.5B-Instruct/parallel-calls: sall -> [('get_weather', '')]`
  - `Qwen2.5-0.5B-Instruct/zero-arg: sall -> [('ping', '')]`
