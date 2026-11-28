"""chainprobe: one entry point for every stage.

  python cli.py up | down | status          start / stop / list the puppet-backed vLLM frontends (CPU only)
  python cli.py frontend                    relations T M K X S P and template knobs on every backend, then the report
  python cli.py constrained                 relation G: tool_choice=required|named, certified by the frontend's grammar
  python cli.py request                     relation E: equivalent spellings of a conversation render the same prompt
  python cli.py api                         the same emission through Chat Completions / Responses / Anthropic Messages
  python cli.py ports                       SGLang, mlx-lm and Ollama parsers (sources under /bulk/agent-serving/sut)
  python cli.py chain                       real agent frameworks, relations A and R (two result sets, two venvs)
  python cli.py confirm                     three reruns + self-contained reproduction record per vLLM candidate
  python cli.py replay N                    replay reproduction record N and print expected / observed
  python cli.py ablate | tally | versions   which relation finds what; consolidated count; older releases and main
  python cli.py all                         everything above in order (about 20 minutes on one machine)

Environment: VLLM_SRC=<checkout> runs the frontend from source; TAG=_x keeps results of that run apart;
SG_SRC / MLX_SRC / OLLAMA_SRC select other versions of the ported systems.  Results: /bulk/agent-serving/cp/.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PY, PY2 = sys.executable, "/bulk/agent-serving/venv2/bin/python"
RES2 = "/bulk/agent-serving/cp/results2"
SPELL = "qwen3 qwen25 hermes3 llama33 gemma4 qwen3coder deepseekv3 kimik2 glm45 minimaxm2 granite4 gptoss lfm2".split()
MORE = "pydanticai,pydanticai-stream,llamaindex,llamaindex-stream,autogen,autogen-stream"


def sh(*cmd, env=None, py=PY):
    print("+", " ".join(cmd), flush=True)
    return subprocess.run([py, *cmd], cwd=HERE, env=dict(os.environ, **(env or {}))).returncode


STAGES = {
    "up": lambda a: sh("backends.py", "up", *(a or ["all"])),
    "down": lambda a: sh("backends.py", "down", *(a or ["all"])),
    "status": lambda a: sh("backends.py", "status"),
    "frontend": lambda a: sh("fe.py", "all", *a) or sh("fe_report.py") or sh("ablate.py"),
    "constrained": lambda a: sh("fc.py", "all", *a) or sh("fc_report.py", "-v"),
    "request": lambda a: sh("spell.py", *(a or SPELL)),
    "api": lambda a: sh("fe_api.py", "all", *a) or sh("fe_api.py", "report"),
    "ports": lambda a: sh("sg.py") or sh("sg_reason.py") or sh("mlxp.py") or sh("olp.py"),
    "chain": lambda a: (sh("explore.py", "all", "--pairs") or sh("chain_report.py")
                        or sh("explore.py", "all", "--pairs", "--drivers=" + MORE, env={"CP_RES": RES2}, py=PY2)
                        or sh("chain_report.py", env={"CP_RES": RES2, "CP_SUM": "2"})),
    "confirm": lambda a: sh("confirm.py"),
    "replay": lambda a: sh("confirm.py", "replay", *a),
    "ablate": lambda a: sh("ablate.py"),
    "tally": lambda a: sh("tally.py"),
    "versions": lambda a: sh("versions.py"),
}
ALL = ["up", "frontend", "constrained", "request", "api", "ports", "confirm", "chain", "tally"]

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help") or sys.argv[1] not in list(STAGES) + ["all"]:
        print(__doc__)
        sys.exit(0 if len(sys.argv) > 1 else 2)
    stage, args = sys.argv[1], sys.argv[2:]
    if stage == "all":
        for s in ALL:
            rc = STAGES[s]([])
            if rc:
                print(f"stage {s} exited with {rc}; continuing", flush=True)
    else:
        sys.exit(STAGES[stage](args) or 0)
