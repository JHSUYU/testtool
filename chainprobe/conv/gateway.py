"""The gateway hop: a LiteLLM proxy in front of the puppet frontends.

  /bulk/agent-serving/venv/bin/python -m conv.gateway            writes /bulk/agent-serving/cp/litellm_gw.yaml and prints the start command

Every core backend is a model of the proxy under its own name; "a>b" is backend a with backend b as its fallback
(router_settings.fallbacks).  Clients named "<client>+gw" in conv/run.py talk to the proxy (conv/drivers.GATEWAY).
The proxy is started in local-development mode without a master key and with the local model-cost map, so that it
makes no outbound request.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import backends as B  # noqa: E402

CORE = "hermes3 qwen3 gemma4 llama33 kimik2 gptoss glm45 minimaxm2 deepseekv31 granite4 lfm2 qwen3coder".split()
CFG = B.RUN + "/litellm_gw.yaml"


def entry(name, n):
    return [f'  - model_name: "{name}"', "    litellm_params:", f"      model: hosted_vllm/{B.model(n)}", f"      api_base: {B.base(n)}/v1", "      api_key: x"]


def main():
    L, fb = ["model_list:"], []
    for n in CORE:
        L += entry(n, n)
    for a in CORE:
        for b in CORE:
            if a != b:
                L += entry(f"{a}>{b}", a)
                fb.append(f'    - {{"{a}>{b}": ["{b}"]}}')
    L += ["litellm_settings:", "  num_retries: 0", "  request_timeout: 40", "  telemetry: false", "router_settings:", "  num_retries: 0", "  fallbacks:"] + fb
    L += ["general_settings:", "  disable_spend_logs: true"]
    open(CFG, "w").write("\n".join(L) + "\n")
    print("wrote", CFG)
    print("start with:\n  cd", B.RUN, "&& LITELLM_DANGEROUSLY_PERMIT_WEAK_OR_UNSET_MASTER_KEY=true LITELLM_TELEMETRY=False LITELLM_LOCAL_MODEL_COST_MAP=True \\\n"
          "  nohup /bulk/agent-serving/venv3/bin/litellm --config", CFG, "--port 4100 --host 127.0.0.1 > litellm_gw.log 2>&1 &")


if __name__ == "__main__":
    main()
