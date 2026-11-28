# [DRAFT - not filed] mlx-lm `minicpm5`: truncated call returned as a call

- Found by replaying real model emissions through the parser exactly as the project's server calls it
  (`chainprobe/sg.py` / `chainprobe/mlxp.py`); no engine involved.
- Evidence (3 examples): 
  - `MiniCPM5-1B/plain-call: cut 24/32 -> ('get_weather', {})`
  - `MiniCPM5-1B/parallel-calls: cut 28/66 -> ('get_weather', {})`
  - `MiniCPM5-1B/typed-args: cut 22/65 -> ('lookup', {})`
