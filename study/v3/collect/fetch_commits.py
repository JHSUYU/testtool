"""Study v3 -- fix-commit population.

Every non-merge commit in the window that touches a frontend-chain source path of a serving system and whose
title matches FIX. Mechanical: the path lists and the regex are the entire selection procedure.
usage: python fetch_commits.py REPOS_DIR OUT_JSON
"""
import json, re, subprocess, sys
WINDOW = ("2025-11-24", "2026-11-24")
PATHS = {
 "vllm": ["vllm/tool_parsers", "vllm/reasoning", "vllm/parser", "vllm/renderers", "vllm/entrypoints/openai",
          "vllm/entrypoints/anthropic", "vllm/entrypoints/serve", "vllm/entrypoints/chat_utils.py",
          "vllm/transformers_utils/chat_templates", "examples", "rust/src/parser", "rust/src/chat"],
 "sglang": ["python/sglang/srt/function_call", "python/sglang/srt/parser", "python/sglang/srt/entrypoints/openai",
            "python/sglang/srt/openai_api", "examples/chat_template"],
 "llama.cpp": ["common", "models/templates", "tools/server"],
 "ollama": ["model/parsers", "model/renderers", "thinking", "harmony", "tools", "openai", "anthropic",
            "middleware", "template"],
 "mlx-lm": ["mlx_lm/tool_parsers", "mlx_lm/chat_templates", "mlx_lm/server.py", "mlx_lm/server_v2",
            "mlx_lm/tokenizer_utils.py"],
}
# file-level filter inside the broad directories
FILE = {
 "vllm": r"tool_pars|reasoning|/parser/|renderers|chat_utils|chat_completion|responses|anthropic|serve/utils|"
         r"chat_templates|\.jinja$|rust/src/(parser|chat)|serving_chat|serving_responses|harmony|protocol",
 "sglang": r".",
 "llama.cpp": r"common/(chat|parsers|jinja|json-partial|peg|regex-partial)|models/templates|"
              r"tools/server/(server|utils)[^/]*\.(cpp|hpp|h)$",
 "ollama": r".",
 "mlx-lm": r".",
}
FIX = re.compile(r"\bfix|bug|regress|crash|incorrect|wrong|broken|\bleak|drop(s|ped|ping)?\b|corrupt|\bhandle\b|"
                 r"prevent|avoid|repair|mis[a-z]+", re.I)
TEST = re.compile(r"(^|/)tests?/|_test\.(go|py)$|test_[^/]*\.py$|/testdata/|test-[^/]*\.(cpp|py)$")

def git(repo, *a):
    return subprocess.run(["git", "-C", repo, *a], capture_output=True, text=True, errors="replace").stdout

out = []
root = sys.argv[1]
for name, paths in PATHS.items():
    repo = f"{root}/{name}"
    log = git(repo, "log", "--no-merges", f"--since={WINDOW[0]}", f"--until={WINDOW[1]}",
              "--format=%x1e%H%x1f%cI%x1f%s%x1f%b%x1f", "--numstat", "--", *paths)
    n_all = n_path = 0
    for rec in log.split("\x1e")[1:]:
        sha, date, title, body, stat = rec.split("\x1f", 4)
        files = []
        for line in stat.strip().splitlines():
            p = line.split("\t")
            if len(p) == 3: files.append({"add": p[0], "del": p[1], "path": p[2]})
        n_all += 1
        src = [f for f in files if re.search(FILE[name], f["path"]) and not TEST.search(f["path"])
               and not f["path"].endswith((".md", ".rst", ".mdx", ".png", ".txt"))]
        if not src: continue
        n_path += 1
        if not FIX.search(title): continue
        # full file list of the commit (to see whether tests were touched)
        allf = [l for l in git(repo, "show", "--no-patch", "--format=", sha).splitlines()]
        names = git(repo, "show", "--name-only", "--format=", sha).split()
        pr = re.search(r"\(#(\d+)\)\s*$", title)
        out.append({"sys": name, "sha": sha, "date": date, "title": title, "body": body.strip()[:1500],
                    "pr": int(pr.group(1)) if pr else None, "src_files": src,
                    "all_files": names, "touches_test": any(TEST.search(n) for n in names)})
    print(f"{name}: commits on paths {n_all}, with chain source files {n_path}, fix-titled "
          f"{sum(1 for o in out if o['sys']==name)}", flush=True)
json.dump({"window": WINDOW, "paths": PATHS, "file_filter": FILE, "fix_regex": FIX.pattern, "commits": out},
          open(sys.argv[2], "w"), indent=1)
