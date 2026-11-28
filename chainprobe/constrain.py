"""The constraint a frontend attaches to a request (tool_choice=required|named, response_format) is a grammar of
what the engine may emit.  It is a third, independently written encoding of the model's wire format, next to the
chat template (which prints calls in history) and the parser (which reads them from output).

  load(so)                      -> ("structural_tag"|"json", obj)
  accepts(so, text)             -> is `text` in the language of the constraint (decided by xgrammar itself)
  render(so, calls, variant)    -> a text for the scripted calls, or None when this module cannot print it.
                                   Callers must still pass it through accepts(): nothing rendered here is trusted.

Printing is the only hand-written part and it is not trusted: every output is certified by the frontend's own
grammar library before use, and an uncertified output is dropped (no test), never reported.
"""
import functools
import json
import re

import xgrammar as xg
from xgrammar import testing as xgt

VARIANTS = ("default", "compact", "indent", "ascii", "padded")


def load(so):
    if not so:
        return None, None
    if "structural_tag" in so:
        v = so["structural_tag"]
        return "structural_tag", (json.loads(v) if isinstance(v, str) else v)
    if "json" in so:
        v = so["json"]
        return "json", (json.loads(v) if isinstance(v, str) else v)
    return next(iter(so)), None


@functools.lru_cache(maxsize=256)
def _grammar(key):
    kind, obj = load(json.loads(key))
    if kind == "structural_tag":
        return xg.Grammar.from_structural_tag(json.dumps(obj))
    if kind == "json":
        return xg.Grammar.from_json_schema(json.dumps(obj), any_whitespace=True, strict_mode=False)
    return None


def accepts(so, text):
    g = _grammar(json.dumps(so, sort_keys=True))
    if g is None:
        return None
    try:
        return bool(xgt._is_grammar_accept_string(g, text))
    except Exception:  # noqa
        return None


# ---------------------------------------------------------------- printing

def _js(v, variant):
    if variant == "compact":
        return json.dumps(v, ensure_ascii=False, separators=(",", ":"))
    if variant == "indent":
        return json.dumps(v, ensure_ascii=False, indent=2)
    if variant == "ascii":
        return json.dumps(v, ensure_ascii=True)
    if variant == "padded":
        return " " + json.dumps(v, ensure_ascii=False, separators=(" , ", " : ")) + " "
    return json.dumps(v, ensure_ascii=False)


def _xml_val(v, variant):
    return v if isinstance(v, str) else _js(v, "default" if variant == "padded" else variant)


def _args_xml(args, style, variant):
    pad = "" if variant == "compact" else "\n"
    out = []
    for k, v in args.items():
        s = _xml_val(v, variant)
        if style == "qwen_xml":
            out.append(f"<parameter={k}>{pad}{s}{pad}</parameter>")
        elif style == "minimax_xml":
            out.append(f'<parameter name="{k}">{s}</parameter>')
        elif style in ("deepseek_xml", "deepseek_v4_1_xml"):
            sp = " " if style == "deepseek_v4_1_xml" else ""
            flag = "true" if isinstance(v, str) else "false"
            out.append(f'<｜DSML｜{sp}parameter name="{k}" string="{flag}">{s}</｜DSML｜{sp}parameter>')
        elif style == "glm_xml":
            out.append(f"<arg_key>{k}</arg_key>{pad}<arg_value>{s}</arg_value>")
        else:
            return None
    return ("\n" if variant != "compact" else "").join(out) + ("\n" if out and variant != "compact" and style != "glm_xml" else "")


class Cannot(Exception):
    pass


def _consts(node):
    if isinstance(node, dict):
        for k in ("begin", "end", "value"):
            if isinstance(node.get(k), str):
                yield node[k]
        for v in node.values():
            yield from _consts(v)
    elif isinstance(node, list):
        for v in node:
            yield from _consts(v)


def _mentions(text, name):
    return re.search(r"(?<![\w\-])" + re.escape(name) + r"(?![\w\-])", text) is not None


def _pick(tags, name):
    hits = [t for t in tags if any(_mentions(c, name) for c in ([t.get("begin", "")] if t.get("type") == "tag" else _consts(t)))]
    if not hits:
        raise Cannot(f"no tag for {name}")
    return hits[0]


def _walk(node, ctx):
    t = node.get("type")
    if t == "structural_tag":
        return _walk(node["format"], ctx)
    if t == "const_string":
        return node["value"]
    if t == "sequence":
        return "".join(_walk(e, ctx) for e in node["elements"])
    if t == "optional":
        return ""
    if t == "regex":
        if node.get("pattern") in (r"\d+", "[0-9]+"):
            return str(ctx.get("index", 0))
        raise Cannot("regex " + str(node.get("pattern")))
    if t == "tag":
        return node["begin"] + _walk(node["content"], ctx) + node["end"]
    if t in ("tags_with_separator", "triggered_tags"):
        calls = ctx["calls"]
        if "call" in ctx:                      # nested inside a per-call tag: not expected
            raise Cannot("nested tags")
        parts = []
        for i, c in enumerate(calls):
            parts.append(_walk(_pick(node["tags"], c["name"]), dict(ctx, call=c, index=i)))
        sep = node.get("separator") or ""
        return sep.join(parts)
    if t == "or":
        if "arg" in ctx:
            raise Cannot("or in arg")
        if "call" in ctx and "argmode" in ctx:
            k = ctx["argmode"]
            el = [e for e in node["elements"] if any(_mentions(c, k) for c in _consts(e))]
            if not el:
                raise Cannot("no element for arg " + k)
            return _walk(el[0], dict(ctx, arg=ctx["call"]["arguments"][k]))
        c = ctx.get("call") or ctx["calls"][0]
        return _walk(_pick(node["elements"], c["name"]), dict(ctx, call=c))
    if t == "star":
        c = ctx.get("call") or ctx["calls"][0]
        return "".join(_walk(node["content"], dict(ctx, call=c, argmode=k)) for k in c["arguments"])
    if t == "any_text":
        if "arg" in ctx:
            return _xml_val(ctx["arg"], ctx["variant"])
        return ctx.get("content") or ""
    if t in ("integer", "boolean", "number", "string", "object", "array"):
        if "arg" in ctx:
            return _js(ctx["arg"], ctx["variant"])
        raise Cannot(t + " outside arg")
    if t == "json_schema":
        c = ctx.get("call") or ctx["calls"][0]
        style = node.get("style") or "json"
        if style == "json":
            return _js(c["arguments"], ctx["variant"])
        s = _args_xml(c["arguments"], style, ctx["variant"])
        if s is None:
            raise Cannot("style " + style)
        return s
    raise Cannot("node " + str(t))


def _arg_key(schema):
    """In the JSON family the array items are {"name": ..., "parameters"|"arguments": ...}."""
    txt = json.dumps(schema)
    for k in ("parameters", "arguments"):
        if f'"{k}"' in txt:
            return k
    return None


def render(so, calls, variant="default", content=None):
    kind, obj = load(so)
    try:
        if kind == "structural_tag":
            return _walk(obj, {"calls": calls, "variant": variant, "content": content})
        if kind == "json":
            if obj.get("type") == "array":
                k = _arg_key(obj)
                if not k:
                    return None
                return _js([{"name": c["name"], k: c["arguments"]} for c in calls], variant)
            if len(calls) == 1:                 # named: the arguments object itself
                return _js(calls[0]["arguments"], variant)
    except (Cannot, KeyError, IndexError, TypeError):
        return None
    return None


def strings(so):
    """Constant strings of the constraint (the format's own markers), longest first."""
    kind, obj = load(so)
    if kind != "structural_tag":
        return []
    out = set()
    for c in _consts(obj):
        for m in re.findall(r"</?[A-Za-z_｜|][^<>\n]{0,40}>|<\|[^|<>\n]{1,40}\|>|<｜[^｜\n]{1,40}｜>|\[/?[A-Z_]{3,30}\]", c):
            out.add(m)
    return sorted(out, key=lambda s: (-len(s), s))
