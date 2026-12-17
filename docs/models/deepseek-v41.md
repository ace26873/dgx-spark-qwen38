# DeepSeek V4.1 Flash 1214 on ds4-dfm-rs on a DGX Spark (beta)

DeepSeek's `DeepSeek-V4.1-Flash-1214` (MIT) in Baekpica's hVQ pack for ds4-dfm-rs (MIT): its 384 routed experts
vector-quantized to about 1.6 bits a weight, the rest in Q4_K with DeepSeek's MTP draft towers, 113.6 GB resident, and
DeepSeek's own two Engram tables (203.1 GB) read from a fast disk as the tokens need them; served by ds4-dfm-rs's own
server (the image its project publishes, pinned by its digest) as `deepseek-v4.1-flash`, text and images in, a window
of 524,288 tokens.

**In beta, never a box's default, the box its own.** The lanes beside every lane do not start beside it, and its Load
stops them first. A 64 GB DGX Spark refuses it.

## One command

```bash
./switch-model.sh deepseek-v41
```

The one-line install sets up its unit and its first Load prepares it: its image (about 3.7 GB to download), the pack's
files (about 318 GB, the Engram tables on the box's internal disk, not a USB one), its model assembled from its 40
parts and its window written in its header. `./install.sh --with-deepseek-v41` installs it at install and proves it.

## Measured on our box (ASUS Ascent GX10, 128 GB)

Through the lane itself on 2026-12-17 (its unit started by the cockpit's Load, the requests sent through the proxy,
the GPU clock capped at 2,000 MHz): ready 169 s after its start, 32.2 tok/s decoding one request (median of three), 24
of 24 tool-call tasks on each of three passes, a prompt of 518,269 tokens read at 1,434 tok/s and its needle found,
its next turn's first token in 0.89 s, and the least memory available 4.3 GiB. The pack's maker measured its routed
experts against the original checkpoint's (teacher-forced, 58,803 held-out tokens, the rest of the model the
original's): a mean KL divergence of 0.253 and the same top token 84.7 % of the time, where the original against
itself, run in other batches, gives 0.044 and 95.4 %.

## In the repo

- [docs/deepseek-v41-lane.md](../deepseek-v41-lane.md), the lane's page: the files, the window and why, the engine's
  settings, the memory, reasoning, images, what it does not have
- [`lanes/install-deepseek-v41.sh`](../../lanes/install-deepseek-v41.sh), its installer, with
  [`lanes/deepseek-v41-files.txt`](../../lanes/deepseek-v41-files.txt), its pinned files, and
  [`lanes/gguf-window.py`](../../lanes/gguf-window.py), which writes the window in the model's header
