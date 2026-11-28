"""Backend zoo: one puppet server per (model family, tool parser, reasoning parser).
Only tokenizer + config + chat template are needed; no weights, no GPU.

  python backends.py fetch [names|all]     download tokenizer/config
  python backends.py up    [names|all]     start puppets (parallel)
  python backends.py down  [names|all]
  python backends.py status
"""
import json
import os
import subprocess
import sys
import time

import httpx

HERE = os.path.dirname(os.path.abspath(__file__))
RUN = "/bulk/agent-serving/cp"
HF = "/bulk/agent-serving/hf"

# name: (port, model, tool parser, reasoning parser, extra args)
ZOO = {
    "qwen3":      (18100, "Qwen/Qwen3-8B", "hermes", "qwen3", []),
    "qwen25":     (18101, "Qwen/Qwen2.5-7B-Instruct", "hermes", None, []),
    "hermes3":    (18102, "NousResearch/Hermes-3-Llama-3.1-8B", "hermes", None, []),
    "llama33":    (18103, "unsloth/Llama-3.3-70B-Instruct", "llama3_json", None, []),
    "gemma4":     (18104, "unsloth/gemma-4-12b-it", "gemma4", "gemma4", []),
    "qwen3coder": (18105, "Qwen/Qwen3-Coder-30B-A3B-Instruct", "qwen3_coder", None, []),
    "deepseekv3": (18106, "deepseek-ai/DeepSeek-V3", "deepseek_v3", None, []),
    "kimik2":     (18107, "moonshotai/Kimi-K2-Instruct", "kimi_k2", None, ["--trust-remote-code"]),
    "glm45":      (18108, "zai-org/GLM-4.5-Air", "glm45", "glm45", []),
    "minimaxm2":  (18109, "MiniMaxAI/MiniMax-M2", "minimax_m2", "minimax_m2", []),
    "granite4":   (18110, "ibm-granite/granite-4.0-h-small", "granite4", None, []),
    "phi4mini":   (18111, "microsoft/Phi-4-mini-instruct", "phi4_mini_json", None, []),
    "mistral":    (18112, "unsloth/Mistral-Small-3.2-24B-Instruct-2506", "mistral", None, ["--tokenizer-mode", "hf"]),
    "gptoss":     (18113, "openai/gpt-oss-20b", "openai", "openai_gptoss", []),
    "lfm2":       (18114, "LiquidAI/LFM2-1.2B", "lfm2", None, []),
}


# ---- extended zoo: one entry per remaining vLLM tool / reasoning parser (table built from the vLLM docs + HF metadata)
TPL = {}          # name -> local chat template file (vLLM-recommended template instead of the model's own)
try:
    for _i, _c in enumerate(json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "zoo_candidates.json")))):
        if _c["name"] in ZOO:
            continue
        ZOO[_c["name"]] = (18120 + _i, _c["model"], _c.get("tool_parser"), _c.get("reasoning_parser"), list(_c.get("extra_args") or []))
        if _c.get("chat_template_url"):
            TPL[_c["name"]] = (_c["chat_template_url"], f"{RUN}/templates/{_c['name']}.jinja")
except FileNotFoundError:
    pass


def base(name):
    return f"http://localhost:{ZOO[name][0]}"


def model(name):
    return ZOO[name][1]


def alive(name):
    try:
        return httpx.get(base(name) + "/v1/models", timeout=2).status_code == 200
    except Exception:  # noqa
        return False


def fetch(names):
    os.environ["HF_HOME"] = HF
    from huggingface_hub import snapshot_download
    for n in names:
        try:
            snapshot_download(ZOO[n][1], allow_patterns=["*.json", "*.jinja", "*.txt", "*.model", "*.py", "tokenizer*"],
                              ignore_patterns=["*.safetensors", "*.bin", "*.gguf", "*.pth", "*.onnx*"])
            if n in TPL and not os.path.exists(TPL[n][1]):
                os.makedirs(os.path.dirname(TPL[n][1]), exist_ok=True)
                r = httpx.get(TPL[n][0], headers={"User-Agent": "research-script"}, timeout=30, follow_redirects=True)
                r.raise_for_status()
                open(TPL[n][1], "w").write(r.text)
            print("fetched", n)
        except Exception as e:  # noqa
            print("FETCH FAILED", n, type(e).__name__, str(e)[:120])


def up(names, wait=240):
    os.makedirs(RUN, exist_ok=True)
    procs = {}
    for n in names:
        if alive(n):
            continue
        port, mdl, tp, rp, extra = ZOO[n]
        cmd = [sys.executable, os.path.join(HERE, "puppet_vllm.py"), "--port", str(port), "--model", mdl] \
            + (["--enable-auto-tool-choice", "--tool-call-parser", tp] if tp else []) + (["--reasoning-parser", rp] if rp else []) + extra
        env = dict(os.environ, HF_HOME=HF, VLLM_TARGET_DEVICE="cpu", VLLM_NO_USAGE_STATS="1", HF_HUB_OFFLINE="1",
                   TOKENIZERS_PARALLELISM="false")
        if os.environ.get("VLLM_SRC"):           # run the frontend from a source checkout (e.g. main) instead of the installed release
            env["PYTHONPATH"] = os.environ["VLLM_SRC"] + os.pathsep + env.get("PYTHONPATH", "")
        if n in TPL and os.path.exists(TPL[n][1]):
            cmd += ["--chat-template", TPL[n][1]]
            env["PUPPET_CHAT_TEMPLATE_TEXT"] = open(TPL[n][1]).read()
        log = open(f"{RUN}/{n}.log", "w")
        procs[n] = subprocess.Popen(cmd, env=env, stdout=log, stderr=subprocess.STDOUT, cwd=RUN, start_new_session=True)
        open(f"{RUN}/{n}.pid", "w").write(str(procs[n].pid))
    t0 = time.time()
    pending = set(procs)
    while pending and time.time() - t0 < wait:
        time.sleep(3)
        for n in list(pending):
            if alive(n):
                pending.discard(n)
            elif procs[n].poll() is not None:
                pending.discard(n)
    return {n: alive(n) for n in names}


def down(names):
    for n in names:
        try:
            os.killpg(int(open(f"{RUN}/{n}.pid").read()), 15)
        except Exception:  # noqa
            pass


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    names = sys.argv[2:] or ["all"]
    names = list(ZOO) if names == ["all"] else names
    if cmd == "fetch":
        fetch(names)
    elif cmd == "up":
        for n, ok in up(names).items():
            print(f"{n:12s} {'up   ' + base(n) if ok else 'FAILED (see ' + RUN + '/' + n + '.log)'}")
    elif cmd == "down":
        down(names)
    else:
        print(json.dumps({n: alive(n) for n in ZOO}))
