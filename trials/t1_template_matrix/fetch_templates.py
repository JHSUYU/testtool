import json, os, sys, urllib.request
OUT = "/bulk/agent-serving/templates"
MODELS = """Qwen/Qwen2.5-7B-Instruct Qwen/Qwen3-8B Qwen/Qwen3.5-9B Qwen/Qwen3.6-35B-A3B Qwen/Qwen3.8-27B Qwen/Qwen3-Coder-30B-A3B-Instruct
deepseek-ai/DeepSeek-R1 deepseek-ai/DeepSeek-V3 deepseek-ai/DeepSeek-V3.2 deepseek-ai/DeepSeek-V4-Flash deepseek-ai/DeepSeek-V4.1-Flash
openai/gpt-oss-20b unsloth/Meta-Llama-3.1-8B-Instruct unsloth/Llama-3.2-3B-Instruct unsloth/Llama-3.3-70B-Instruct
unsloth/Mistral-7B-Instruct-v0.3 unsloth/Mistral-Small-3.2-24B-Instruct-2506 unsloth/Devstral-Small-2507 mistralai/Mistral-7B-Instruct-v0.2
google/gemma-4-31B-it unsloth/gemma-3-4b-it unsloth/gemma-4-12b-it
zai-org/GLM-4.5-Air zai-org/GLM-4.7-Flash zai-org/GLM-5.3 MiniMaxAI/MiniMax-M2 MiniMaxAI/MiniMax-M2.5
moonshotai/Kimi-K2-Instruct moonshotai/Kimi-K3 nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B-BF16
NousResearch/Hermes-3-Llama-3.1-8B NousResearch/Arete-27B microsoft/Phi-4-mini-instruct ibm-granite/granite-3.3-8b-instruct ibm-granite/granite-4.0-h-small
tencent/Hy3 LiquidAI/LFM3-1.7B LiquidAI/LFM2-1.2B thinkingmachines/Inkling HuggingFaceTB/SmolLM2-135M-Instruct ornith-ai/Ornith-1.0-9B openbmb/MiniCPM5-2B""".split()
def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "curl/8"}), timeout=30).read()
for m in MODELS:
    d = os.path.join(OUT, m.replace("/", "__")); os.makedirs(d, exist_ok=True)
    tpl = None; src = None; extra = {}
    try:
        cfg = json.loads(get(f"https://huggingface.co/{m}/resolve/main/tokenizer_config.json"))
        extra = {k: cfg.get(k) if not isinstance(cfg.get(k), dict) else cfg[k].get("content") for k in ("bos_token", "eos_token", "pad_token", "unk_token")}
        if cfg.get("chat_template"): tpl, src = cfg["chat_template"], "tokenizer_config.json"
    except Exception as e:
        extra = {"_cfg_err": str(e)[:80]}
    try:
        tpl2 = get(f"https://huggingface.co/{m}/resolve/main/chat_template.jinja").decode()
        tpl, src = tpl2, "chat_template.jinja"
    except Exception as e:
        pass
    if isinstance(tpl, list):
        extra["_named"] = [t["name"] for t in tpl]
        tpl = {t["name"]: t["template"] for t in tpl}
        tpl = tpl.get("tool_use") or tpl.get("default")
    if tpl is None:
        print("MISS", m, extra); continue
    open(os.path.join(d, "chat_template.jinja"), "w").write(tpl)
    json.dump({"model": m, "src": src, **extra}, open(os.path.join(d, "meta.json"), "w"))
    print("OK  ", m, src, len(tpl), "tools" if "tools" in tpl else "NO-TOOLS", "raise" if "raise_exception" in tpl else "")
