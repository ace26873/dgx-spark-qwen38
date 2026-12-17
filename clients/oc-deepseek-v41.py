#!/usr/bin/env python3
"""The DeepSeek V4.1 Flash 1214 lane's opencode provider (beta), in one place.

install.sh's generator writes it into the opencode config once the lane is installed, and
switch-model.sh adds it to a config written before that, so both take it from here and the two
cannot drift.

Usage: oc-deepseek-v41.py <base_url> <api-key file> <ctx> <out> <name>
prints {"provider": {"deepseek-v41": ...}}, the shape oc-merge-limits.py --add-providers reads.
       oc-deepseek-v41.py --limits <ctx> <out>
prints "<context> <input> <output>", the limit block alone, for oc-merge-limits.py <file> deepseek-v41
deepseek-v4.1-flash <context> <output> --input <input> on a config that has the provider already.

<ctx> <out> is the lane's pair (oc-limits.sh deepseek-v41), the limits opencode 1.x gets, for the window its clients
are given (WINDOW). With OC_MAJOR=2 in the environment (install.sh and switch-model.sh export the OpenCode the box
serves), the limits are OpenCode 2's: the window less 1 % in limit.context and the compaction's in limit.input
(oc-fit-limits.py, v2_context and v2_input, which say why).
"""
import importlib.util
import json
import os
import sys

# ds4-dfm-rs reads a chat request's reasoning effort at its top (reasoning_effort: its names max, high, low and none,
# xhigh as its high, medium and minimal as its low, off as none, or an integer from 1 to 100: its route/mod.rs and
# format.rs) and never reads chat_template_kwargs, where opencode's variants put the level on every lane of this box: the
# proxy moves it to the top for this engine (keepalive-proxy.py, ds4_effort). V4.1 reasons only when asked, at high when
# asked with no level (the engine's defaults, its ds4-server-rs.rs). Four variants by the engine's names, high first as a
# picker lists it; none turns the reasoning off, for a quick answer.
LEVELS = ("high", "max", "low", "none")
# The lane's window, 524,288 tokens, which its installer writes in the model's header in place of the pack's 1,048,576
# (install-deepseek-v41.sh, THE WINDOW), and its clients are given whole: ds4-dfm-rs admits a request only while the
# box's available memory covers twice its prefill's peak, which it counts on the whole prompt, a turn that reuses the
# conversation's KV included (its v41_run.rs), and that peak grows by 276 MiB past 524,288 tokens, 552 of what it asks
# (its index draft doubles: ds4_v41_prefill_bytes). Measured on the reference box at the pack's window, started at its
# unit's memory gate (2026-12-16): at 515,604 tokens a conversation's next turn passed with 0.4 GiB to spare, and a
# second prompt of that size with 0.3; at 1,000,032 its next turn was refused, short by 1.2 GiB. At the lane's window
# each asks 904 MiB less.
WINDOW = 524_288


def _module(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(os.path.dirname(os.path.abspath(__file__)), file))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def limits(ctx, out, major):
    """The limit block for the OpenCode the box serves: the pair on 1.x; on 2, the window less 1 % in limit.context
    and in limit.input the largest whose compaction point leaves the whole answer within 0.99 of it, as the Qwen4
    35B-A3B lane's (oc-fit-limits.py, v2_limits), for the window its clients are given rather than the engine's."""
    if major != "2":
        return {"context": ctx, "input": ctx, "output": out}
    fit = _module("oc_fit_limits", "oc-fit-limits.py")
    context = fit.v2_context(WINDOW)
    return {"context": context, "input": fit.v2_input(context, out), "output": out}


def provider(base_url, key_file, ctx, out, name, major=None):
    """The provider block. The lane loads the model's vision tower (--vision-gguf), so opencode may attach an image.
    interleaved: with a tool declared, DeepSeek's encoding keeps the reasoning of the turns before in the conversation,
    which ds4-dfm-rs reads from each assistant message's reasoning_content; opencode sends it back there (1.19.6 and 2.5.1
    both read the key), else the prompt the engine kept differs from the one sent and less of it is reused."""
    major = major if major is not None else os.environ.get("OC_MAJOR", "1")
    return {
        "npm": "@ai-sdk/openai-compatible",
        "name": "DeepSeek V4.1 Flash 1214 (DGX Spark, beta)",
        "options": {"baseURL": base_url, "apiKey": f"{{file:{key_file}}}"},
        "models": {"deepseek-v4.1-flash": {
            "name": name,
            "limit": limits(ctx, out, major),
            "interleaved": {"field": "reasoning_content"},
            "variants": {lvl: {"chat_template_kwargs": {"reasoning_effort": lvl}} for lvl in LEVELS},
            "attachment": True,
            "modalities": {"input": ["text", "image"], "output": ["text"]},
        }},
    }


def _counts(*args):
    try:
        got = [int(a) for a in args]
    except ValueError:
        print("ctx and out are token counts", file=sys.stderr)
        sys.exit(2)
    if any(v <= 0 for v in got):
        print("ctx and out are token counts", file=sys.stderr)
        sys.exit(2)
    return got


def main():
    if len(sys.argv) == 4 and sys.argv[1] == "--limits":
        ctx, out = _counts(*sys.argv[2:4])
        lim = limits(ctx, out, os.environ.get("OC_MAJOR", "1"))
        print(lim["context"], lim["input"], lim["output"])
        return
    if len(sys.argv) != 6:
        print(__doc__.strip(), file=sys.stderr)
        sys.exit(2)
    base_url, key_file, ctx, out, name = sys.argv[1:6]
    ctx, out = _counts(ctx, out)
    print(json.dumps({"provider": {"deepseek-v41": provider(base_url, key_file, ctx, out, name)}}, indent=2))


if __name__ == "__main__":
    main()
