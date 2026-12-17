#!/usr/bin/env python3
"""The cockpit follows the DeepSeek V4.1 Flash 1214 lane on ds4-dfm-rs's own facts (beta, 2026-12-16).

Its engine answers as ds4-dfm-rs's source writes its answers (crates/ds4-server: models.rs's /v1/models, owned_by
"ds4.c" and context_length; metrics.rs's ds4_* page, its counters moved by serve.rs when a request ends): no /health
(404), no key of its own (it listens on the loopback and the proxy holds the box's), one request at a time. Its boot is
the log of the lane's start on the reference box (2026-12-16), its lines as ds4-dfm-rs wrote them. The module is
imported with its environment pointed at a throwaway box; the proxy it stops generations through is this file's fake.
"""
import http.server
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

HERE = Path(__file__).resolve()
DASH = HERE.parents[1]
REPO = HERE.parents[2]
sys.path.insert(0, str(HERE.parent))
from test_page_behaviour import run  # noqa: E402

U = "qwen38-deepseek-v41.service"
SERVED = "deepseek-v4.1-flash"
MODEL = "DeepSeek-V4.1-Flash-vq8sh14-q4k-mtpnative.gguf"
MODELS = {"object": "list", "data": [{"id": SERVED, "object": "model", "created": 1767225600, "owned_by": "ds4.c",
                                       "name": SERVED, "context_length": 524288,
                                       "top_provider": {"context_length": 524288, "max_completion_tokens": 393216,
                                                        "is_moderated": False}}]}


def metrics(inflight=0, queued=0, completed=0, canceled=0, computed=0, cached=0, decoded=0, steps=0):
    """A /metrics page as ds4-dfm-rs writes it (metrics.rs, render_metrics_prefix and the runtime block), the counters the
    cockpit reads among others it does not, and its speed gauges at the 0 its server leaves them at."""
    return (f"# TYPE ds4_uptime_seconds gauge\nds4_uptime_seconds 600\n"
            f"# TYPE ds4_requests_started_total counter\nds4_requests_started_total {completed + canceled + inflight}\n"
            "# TYPE ds4_requests_total counter\n"
            f'ds4_requests_total{{outcome="completed"}} {completed}\nds4_requests_total{{outcome="failed"}} 0\n'
            f'ds4_requests_total{{outcome="canceled"}} {canceled}\nds4_requests_total{{outcome="refused_deep_serial"}} 0\n'
            f"# TYPE ds4_requests_inflight gauge\nds4_requests_inflight {inflight}\n"
            f"# TYPE ds4_clients_connected gauge\nds4_clients_connected {inflight}\n"
            f"# TYPE ds4_queue_depth gauge\nds4_queue_depth {queued}\n"
            '# TYPE ds4_admits_total counter\nds4_admits_total{kind="cold"} 1\nds4_admits_total{kind="warm"} 2\n'
            "# TYPE ds4_tokens_prefilled_total counter\n"
            f'ds4_tokens_prefilled_total{{kind="computed"}} {computed}\nds4_tokens_prefilled_total{{kind="cached"}} {cached}\n'
            f"# TYPE ds4_tokens_decoded_total counter\nds4_tokens_decoded_total {decoded}\n"
            f"# TYPE ds4_decode_steps_total counter\nds4_decode_steps_total {steps}\n"
            "# TYPE ds4_spec_accept_ratio gauge\nds4_spec_accept_ratio 0.0000\n"
            "# TYPE ds4_decode_tok_s gauge\nds4_decode_tok_s 0.00\n# TYPE ds4_tok_per_step gauge\nds4_tok_per_step 0.000\n"
            '# TYPE ds4_memory_observation_bytes gauge\nds4_memory_observation_bytes{kind="free"} 8196771840\n')


# its start on the reference box (2026-12-17, its unit's journal), from its first line to the one that says it listens
# (fixtures/ds4-boot.log), all of it but its line on aligned artifacts, whose dash this repository keeps out
BOOT = (HERE.parent / "fixtures" / "ds4-boot.log").read_text().splitlines()
ENV_BEFORE = {}


def setUpModule():
    ENV_BEFORE.update(os.environ)


def tearDownModule():
    for name in set(os.environ) - set(ENV_BEFORE):
        del os.environ[name]
    os.environ.update(ENV_BEFORE)


class Engine(http.server.BaseHTTPRequestHandler):
    """ds4-server as the cockpit meets it, and the proxy's stop route on the same port: what each was asked, and with
    which key."""
    asked: list = []
    page = metrics()
    up = True                      # False: its model still loading, its port not open yet (no answer)
    proxy_answer = {"stopped": 1, "abort_all": False, "finishing": 0}

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        out = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def do_GET(self):
        path = self.path.split("?")[0]
        Engine.asked.append(("GET", path, self.headers.get("Authorization")))
        if not Engine.up:
            return self._send(503, "")
        if path == "/v1/models":
            self._send(200, json.dumps(MODELS) + "\n")
        elif path == "/metrics":
            self._send(200, Engine.page, "text/plain; version=0.0.4")
        else:
            self._send(404, '{"error":{"message":"not found"}}')

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        Engine.asked.append(("POST", self.path, self.headers.get("Authorization"), body))
        if self.path == "/proxy/stop":
            return self._send(200, json.dumps(Engine.proxy_answer))
        self._send(404, '{"error":{"message":"not found"}}')


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.box = Path(tempfile.mkdtemp(prefix="cockpit-deepseek-"))
        cls.engine = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Engine)
        cls.engine.daemon_threads = True
        threading.Thread(target=cls.engine.serve_forever, daemon=True).start()
        port = cls.engine.server_port
        os.environ.update(COCKPIT_DRY_RUN="1", COCKPIT_CONFIG_DIR=str(cls.box), COCKPIT_REPO_DIR=str(REPO),
                          COCKPIT_PORT="0", COCKPIT_AGENT_PORT="0", COCKPIT_AUTOHEAL="0",
                          COCKPIT_ENGINE=f"http://127.0.0.1:{port}", COCKPIT_PROXY=f"http://127.0.0.1:{port}")
        os.environ.pop("COCKPIT_DS4_MEM_FLOOR_GIB", None)
        os.environ.pop("COCKPIT_MEM_FLOOR_GIB", None)
        (cls.box / "api-key").write_text("test-key\n")
        sys.path.insert(0, str(DASH))
        spec = importlib.util.spec_from_file_location("cockpit_deepseek_under_test", DASH / "cockpit.py")
        cls.ck = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.ck)
        # its unit as its installer renders it: ds4-dfm-rs's server on the model it mounts
        cls.unit = cls.box / U
        cls.unit.write_text(
            "ExecStart=/bin/bash -c 'exec /usr/bin/docker run --rm --name qwen38-deepseek-v41 --gpus all \\\n"
            f"  --mount type=bind,source={cls.box}/{MODEL},target=/models/{MODEL},readonly \\\n"
            f"  --mount type=bind,source={cls.box}/kv,target=/kv \\\n"
            "  --entrypoint /usr/local/bin/ds4-server \\\n"
            "  cr.hf.co/baekpica/ds4-dfm-rs@sha256:" + "e" * 64 + " \\\n"
            f"    --cuda -m /models/{MODEL} --engram-dir /engram --model-id {SERVED} \\\n"
            "    --kv-disk-dir /kv --host 127.0.0.1 --port 30000'\n")
        cls.ck.DEEPSEEK_V41_UNIT_PATH = cls.unit

    @classmethod
    def tearDownClass(cls):
        cls.engine.shutdown()
        cls.engine.server_close()
        shutil.rmtree(cls.box, ignore_errors=True)

    def setUp(self):
        Engine.asked.clear()
        Engine.page, Engine.up = metrics(), True
        Engine.proxy_answer = {"stopped": 1, "abort_all": False, "finishing": 0}
        self.ck.UNIT_TARGET_CACHE.clear()

    def serving(self, unit, state="ready"):
        with self.ck.LIFE_LOCK:
            saved = dict(self.ck.LIFE.get("states") or {})
            self.ck.LIFE["states"] = {unit: state} if unit else {}
        self.addCleanup(lambda: self.ck.LIFE.__setitem__("states", saved))

    def fake(self, name, value):
        saved = getattr(self.ck, name)
        setattr(self.ck, name, value)
        self.addCleanup(setattr, self.ck, name, saved)

    def keys_sent_to_the_engine(self):
        return [a for a in Engine.asked if a[0] == "GET" and a[2] is not None]


class ItsFacts(Base):
    def test_its_load_is_read_off_its_metrics_with_no_key(self):
        # the requests it holds (the one it runs and those queued behind it) and those queued, in the /get_load shape the
        # rest of the cockpit reads: num_reqs counts the queued ones too
        f = self.ck.ds4_metrics_facts(metrics(inflight=3, queued=2, decoded=300, steps=100))
        self.assertEqual(f, {"inflight": 3, "queued": 2, "decoded": 300.0, "steps": 100.0})
        self.ck._SPEC_READS.clear()
        Engine.page = metrics(inflight=3, queued=2, decoded=300, steps=100)
        load = self.ck.ds4_load(3)[0]
        self.assertEqual((load["num_reqs"], load["num_waiting_reqs"]), (3, 2))
        self.assertIsNone(load["accept_len"], "one read is no window")
        # what a decode step gave over the window: its decoded tokens over its steps, its multi-token prediction's yield
        Engine.page = metrics(inflight=1, decoded=900, steps=300)
        self.assertAlmostEqual(self.ck.ds4_load(3)[0]["accept_len"], 600 / 200)
        self.assertEqual([a[1] for a in Engine.asked], ["/metrics", "/metrics"])
        self.assertEqual(self.keys_sent_to_the_engine(), [], "the box's key went to an engine that has none")

    def test_the_fast_tier_reads_its_load_and_asks_its_models_never_a_health(self):
        self.serving(U)
        self.fake("mem_available_gib", lambda: 40.0)
        self.ck.HEALTH.update(ok=False, ts=0.0)
        out = self.ck.collect_engine_fast()
        self.assertEqual((out["load"][0]["num_reqs"], out["healthy"]), (0, True))
        self.assertIn(("GET", "/v1/models", None), Engine.asked)
        self.assertNotIn("/health", [a[1] for a in Engine.asked])
        self.assertEqual(self.keys_sent_to_the_engine(), [])

    def test_its_engine_panel_reads_its_models_with_no_key(self):
        self.fake("run", lambda argv, **kw: "")          # the proxy's unit, whose ceiling the panel reads: none here
        info = self.ck.ds4_engine_info()
        i = info["info"]
        self.assertEqual((i["served_model_name"], i["context_length"], i["max_running_requests"], i["quantization"]),
                         (SERVED, 524288, 1, "hVQ"))
        # it publishes no version; its pool is its window, the one conversation it holds the next turn of, which its
        # installer writes in the model (524,288 tokens), not a pool the page would keep from the lane before
        self.assertEqual((i["version"], i["max_total_num_tokens"]), (None, 524288))
        self.assertEqual(i["model_path"], "Baekpica/DeepSeek-V4.1-Flash-1214-VQ-GGUF")
        self.assertEqual(info["served_target"], "deepseek-v41")
        self.assertEqual(self.keys_sent_to_the_engine(), [])
        self.assertNotIn("/server_info", [a[1] for a in Engine.asked])

    def test_its_pack_is_the_one_its_installer_pins(self):
        import re
        repo = re.search(r'^DEEPSEEK_V41_REPO="([^"]+)"', (REPO / "lanes/install-deepseek-v41.sh").read_text(), re.M).group(1)
        self.assertEqual(self.ck.rg.PIN_MODELS["DEEPSEEK_V41_REV"], repo)
        self.assertEqual(self.ck.TARGET_PIN["deepseek-v41"], "DEEPSEEK_V41_REV")
        self.assertNotIn("deepseek-v41", self.ck.TARGET_FILES, "its files are no Hugging Face cache's")

    def test_its_unit_names_the_pinned_pack_and_its_target(self):
        self.assertEqual(self.ck.unit_target(U), {"model": "Baekpica/DeepSeek-V4.1-Flash-1214-VQ-GGUF", "target": "deepseek-v41"})
        self.assertIsNone(self.ck.checkpoint_bytes(U))
        # a unit of the lane before it, on llama.cpp's server, serves none of it
        text = self.unit.read_text()
        self.addCleanup(self.unit.write_text, text)
        self.unit.write_text("ExecStart=/bin/bash -c 'exec /usr/bin/docker run ghcr.io/ggml-org/llama.cpp@sha256:" + "a" * 64
                             + " -m /models/DeepSeek-V4.1-Flash-1214-Spark-110G-00001-of-00009.gguf'\n")
        self.ck.UNIT_TARGET_CACHE.clear()
        self.assertEqual(self.ck.unit_target(U), {"model": None, "target": None})

    def test_its_boot_is_read_in_its_log(self):
        lc = self.ck.lc
        at = {needle: next(i for i, ln in enumerate(BOOT) if needle in ln)
              for needle in ("CUDA backend initialized on", "8.50 GiB cached", "104.33 GiB cached", "cache prepared",
                             "listening on")}
        self.assertEqual(lc.parse_ds4_boot_log(BOOT[:1])["stage"], "init")
        self.assertEqual(lc.parse_ds4_boot_log(BOOT[:at["CUDA backend initialized on"] + 1])["stage"], "init")
        weights = lc.parse_ds4_boot_log(BOOT[:at["8.50 GiB cached"] + 1])
        self.assertEqual((weights["stage"], weights["detail"]), ("loading-weights", "the model's weights, 8.50 GiB read"))
        self.assertEqual(lc.parse_ds4_boot_log(BOOT[:at["104.33 GiB cached"] + 1])["detail"],
                         "the model's weights, 104.33 GiB read")
        warm = lc.parse_ds4_boot_log(BOOT[:at["listening on"]])
        self.assertEqual((warm["stage"], warm["fired_up"]), ("warming-up", False))
        done = lc.parse_ds4_boot_log(BOOT)
        self.assertTrue(done["fired_up"])
        self.assertEqual(done["done"], list(lc.DS4_STAGES))
        # the lines it writes once it listens are no new start
        self.assertEqual(lc.parse_ds4_boot_log(BOOT + BOOT[:1])["stage"], "warming-up")
        self.assertIn(U, lc.ENGINE_UNITS)
        self.assertNotIn(U, lc.TEXT_UNITS)            # none of SGLang's belts reads it
        self.assertEqual(lc.REFERENCE_BOOT_S[U], 180.0)

    def test_its_state_is_its_container_and_its_models(self):
        # up and not answering: starting, at the stage its log says; up and answering /v1/models: ready
        self.fake("container_id", lambda name: "c0ffee" if name == "qwen38-deepseek-v41" else "")
        self.fake("_ds4_log", lambda container: BOOT[:BOOT.index("ds4: CUDA loading model tensors 8.50 GiB cached") + 1])
        Engine.up = False
        st, boot, running = self.ck.ds4_engine_state(U, active="active", sub="running", prev_state="starting",
                                                     enter_key="111")
        self.assertTrue(running)
        self.assertEqual((st["state"], boot["detail"]), ("loading-weights", "the model's weights, 8.50 GiB read"))
        Engine.up = True
        st, _, _ = self.ck.ds4_engine_state(U, active="active", sub="running", prev_state="loading-weights",
                                            enter_key="111")
        self.assertEqual(st["state"], "ready")
        self.assertNotIn("/health", [a[1] for a in Engine.asked])
        self.assertEqual(self.keys_sent_to_the_engine(), [])


class ItsStart(Base):
    def test_it_is_startable_with_the_mark_of_its_pins_and_not_without(self):
        """Its unit's head refuses the start without the mark of its pins (install-deepseek-v41.sh): read as startable
        with its files whole and the mark gone (a fetch cut short after its files came), as the boot lane its Load skipped
        the switch that makes the mark, stopped the lane that served and started a unit that stopped again, its message
        sending back to the same Load (found in review, 2026-12-17). Its unit as its installer renders it, from its
        template."""
        box = Path(tempfile.mkdtemp(prefix="cockpit-deepseek-start-"))
        self.addCleanup(shutil.rmtree, box, True)
        (box / "check").mkdir()
        check = box / "check" / "llamacpp-files.sh"
        check.write_text("#!/bin/bash\n")
        files = []
        for name in (MODEL, "DeepSeek-V4.1-Flash.vision.gguf", "model-00047-of-00048.safetensors",
                     "model-00048-of-00048.safetensors", "seccomp-deepseek-v41.json"):
            (box / name).write_text("x")
            files.append(str(box / name))
        mark = box / ".checked" / "pins-0123456789abcdef"
        mark.parent.mkdir()
        text = (REPO / "systemd" / "qwen38-deepseek-v41.service.template").read_text()
        for key, value in {"__HOME__/.config/qwen38/llamacpp-files.sh": str(check), "__FILES__": " ".join(files),
                           "__PINS_MARK__": str(mark), "__TARGET__": "deepseek-v41"}.items():
            text = text.replace(key, value)
        unit = box / U
        unit.write_text(text)
        self.fake("DEEPSEEK_V41_UNIT_PATH", unit)
        self.fake("lane_prepared", lambda lane: True)
        self.assertIs(self.ck.lane_startable("deepseek-v41"), False, "its mark gone, its start is refused")
        mark.write_text("")
        self.assertIs(self.ck.lane_startable("deepseek-v41"), True)
        (box / MODEL).write_text("")
        self.assertIs(self.ck.lane_startable("deepseek-v41"), False, "its model empty")


class ItsMemoryFloor(Base):
    def test_the_floor_is_its_own_while_it_holds_the_port(self):
        self.assertEqual((self.ck.MEM_FLOOR_GIB, self.ck.DS4_MEM_FLOOR_GIB), (3.0, 2.0))
        self.serving(None)
        self.assertEqual(self.ck.mem_floor_gib(), 3.0)
        # from its boot to its stop: its load takes the box's memory down to about 8 GiB available before it serves
        for state in ("loading-weights", "ready", "degraded"):
            with self.subTest(state=state):
                self.serving(U, state)
                self.assertEqual(self.ck.mem_floor_gib(), 2.0)
        self.serving("qwen38-sglang.service")
        self.assertEqual(self.ck.mem_floor_gib(), 3.0)

    def test_the_page_is_told_the_floor_in_force(self):
        self.serving(U)
        self.fake("mem_available_gib", lambda: 2.5)        # under the other lanes' 3 GiB, over its 2: no stop
        events = []
        self.fake("add_event", lambda kind, text: events.append(kind))
        Engine.page = metrics(inflight=1)
        out = self.ck.collect_engine_fast()
        self.assertEqual(out["mem_floor"]["gib"], 2.0)
        self.assertNotIn("mem_floor", events)

    def test_the_stop_carries_the_floor_in_force_to_the_proxy(self):
        self.serving(U)
        done = self.ck.engine_abort_all(why="MemAvailable 1.9 GiB under the 2 GiB floor with 1 running")
        self.assertEqual(done["stopped"], 1)
        (method, path, auth, body), = [a for a in Engine.asked if a[0] == "POST"]
        self.assertEqual((method, path, auth), ("POST", "/proxy/stop", "Bearer test-key"))
        self.assertEqual((body["kind"], body["floor_gib"]), ("floor", 2.0))
        self.serving(None)
        Engine.asked.clear()
        Engine.proxy_answer = {"stopped": 2, "abort_all": True}
        self.ck.engine_abort_all(why="floor")
        self.assertEqual([a[3]["floor_gib"] for a in Engine.asked if a[0] == "POST"], [3.0])

    def test_a_stop_that_cut_nothing_says_it_has_no_route_for_one_sent_straight(self):
        self.serving(U)
        Engine.proxy_answer = {"stopped": 0, "abort_all": False, "finishing": 0}
        with self.assertRaises(RuntimeError) as e:
            self.ck.engine_abort_all(why="floor")
        self.assertIn("ds4-dfm-rs has no route that aborts one sent to it straight", str(e.exception))
        self.assertEqual([a[1] for a in Engine.asked], ["/proxy/stop"], "the engine was sent an abort it has no route for")


class ItsFloorFromTheEnvironment(unittest.TestCase):
    def test_its_own_variable_moves_it_and_the_other_lanes_floor_stays(self):
        box = Path(tempfile.mkdtemp(prefix="cockpit-deepseek-floor-"))
        self.addCleanup(shutil.rmtree, box, True)
        (box / "api-key").write_text("test-key\n")
        env = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(env)))
        os.environ.update(COCKPIT_DRY_RUN="1", COCKPIT_CONFIG_DIR=str(box), COCKPIT_REPO_DIR=str(REPO), COCKPIT_PORT="0",
                          COCKPIT_AGENT_PORT="0", COCKPIT_AUTOHEAL="0", COCKPIT_ENGINE="http://127.0.0.1:1",
                          COCKPIT_PROXY="http://127.0.0.1:1", COCKPIT_DS4_MEM_FLOOR_GIB="2.25")
        os.environ.pop("COCKPIT_MEM_FLOOR_GIB", None)
        sys.path.insert(0, str(DASH))
        spec = importlib.util.spec_from_file_location("cockpit_deepseek_floor_under_test", DASH / "cockpit.py")
        ck = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ck)
        self.assertEqual((ck.DS4_MEM_FLOOR_GIB, ck.MEM_FLOOR_GIB), (2.25, 3.0))
        with ck.LIFE_LOCK:
            ck.LIFE["states"] = {U: "ready"}
        self.assertEqual(ck.mem_floor_gib(), 2.25)


class WhatItCannotDo(Base):
    def test_its_refusals_are_in_its_own_name(self):
        self.serving(U)
        for action in ("flush_cache", "fit_opencode"):
            with self.subTest(action=action):
                why = self.ck.ds4_cannot(action)
                self.assertTrue(why.startswith("The DeepSeek V4.1 Flash 1214 lane"), why)
                code, out = self.ck.start_action(action, {})
                self.assertEqual((code, out["reasons"]), (409, [why]))
        self.assertIn("keeps its conversations' KV itself, on the disk", self.ck.ds4_cannot("flush_cache"))
        self.assertIn("the 512K window it gives its clients decides them", self.ck.ds4_cannot("fit_opencode"))
        self.assertIsNone(self.ck.ds4_cannot("smoke"))
        ok, lines, data = self.ck.job_flush_cache(None)
        self.assertFalse(ok)
        self.assertEqual(data["reason"], "unsupported")
        self.assertIn("ds4-dfm-rs has no cache flush route", lines[0])

    def test_the_canary_never_generates_on_it(self):
        self.serving(U)
        d = self.ck.collect_canary()
        self.assertTrue(d.get("skipped"), d)
        self.assertEqual(d["why"], "the DeepSeek V4.1 Flash 1214 lane is checked by ds4-dfm-rs's GET /v1/models, not by a generation")
        self.assertEqual([a for a in Engine.asked if a[0] == "POST"], [])

    def test_system_one_is_not_offered_on_it(self):
        self.serving(U)
        out = self.ck.systemone_available()
        self.assertFalse(out["available"])
        self.assertIn("the DeepSeek V4.1 Flash 1214 lane is serving", out["reason"])


class ItsPackInTheLibrary(Base):
    def files_list(self, sizes):
        repo = self.box / "repo"
        (repo / "lanes").mkdir(parents=True, exist_ok=True)
        lines = [f"part DeepSeek-V4.1-Flash.part{i:02d}={'0' * 64}:10" for i in range(1, 41)]
        lines += [f"vision DeepSeek-V4.1-Flash.vision.gguf={'1' * 64}:{sizes[0]}",
                  f"engram deepseek-engram/model-00047-of-00048.safetensors={'2' * 64}:{sizes[1]}",
                  f"engram deepseek-engram/model-00048-of-00048.safetensors={'3' * 64}:{sizes[2]}",
                  f"assembled {MODEL}={'4' * 64}:{sizes[3]}"]
        (repo / "lanes" / "deepseek-v41-files.txt").write_text("# a comment\n" + "\n".join(lines) + "\n")
        self.fake("REPO_DIR", repo)

    def folder(self):
        d = self.box / "pack"
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir()
        (self.box / "deepseek-v41-dir").write_text(f"{d}\n")
        self.addCleanup(lambda: (self.box / "deepseek-v41-dir").unlink(missing_ok=True))
        return d

    def test_its_real_list_is_read_whole(self):
        # the installer's own list: 40 ranges and the 4 files its unit mounts; none of them here is an absent pack
        self.folder()
        self.assertEqual(self.ck.deepseek_v41_state(), "absent")

    def test_complete_incomplete_absent_and_unknown(self):
        self.files_list((4, 5, 6, 7))
        d = self.folder()
        self.assertEqual(self.ck.deepseek_v41_dir(), d)
        self.assertEqual(self.ck.deepseek_v41_state(), "absent")
        # a range fetched into its own cache, or the model being assembled, is a pack begun
        blobs = d / ".fetch" / "hub" / "models--Baekpica--DeepSeek-V4.1-Flash-1214-VQ-GGUF" / "blobs"
        blobs.mkdir(parents=True)
        (blobs / ("5" * 64)).write_bytes(b"x")
        self.assertEqual(self.ck.deepseek_v41_state(), "incomplete")
        shutil.rmtree(d / ".fetch")
        (d / (MODEL + ".assembling")).write_bytes(b"x")
        self.assertEqual(self.ck.deepseek_v41_state(), "incomplete")
        (d / (MODEL + ".assembling")).unlink()
        # the four files it serves, each of its pinned size, a link to another disk followed
        elsewhere = self.box / "elsewhere"
        elsewhere.mkdir(exist_ok=True)
        (elsewhere / "e48").write_bytes(b"x" * 6)
        (d / "deepseek-engram").mkdir()
        (d / "DeepSeek-V4.1-Flash.vision.gguf").write_bytes(b"x" * 4)
        (d / "deepseek-engram" / "model-00047-of-00048.safetensors").write_bytes(b"x" * 5)
        (d / "deepseek-engram" / "model-00048-of-00048.safetensors").symlink_to(elsewhere / "e48")
        (d / MODEL).write_bytes(b"x" * 6)                # one byte short of its pin
        self.assertEqual(self.ck.deepseek_v41_state(), "incomplete")
        (d / MODEL).write_bytes(b"x" * 7)
        self.assertEqual(self.ck.deepseek_v41_state(), "complete")
        # a list it cannot read whole says nothing of the pack
        self.fake("DS4_FILES_LIST", "lanes/no-such-list.txt")
        self.assertEqual(self.ck.deepseek_v41_state(), "unknown")

    def test_a_folder_that_is_no_absolute_path_is_the_default_one(self):
        (self.box / "deepseek-v41-dir").write_text("relative/pack\n")
        self.addCleanup(lambda: (self.box / "deepseek-v41-dir").unlink(missing_ok=True))
        self.assertEqual(self.ck.deepseek_v41_dir(), Path.home() / ".local/share/qwen38-deepseek-v41")


class ItsClientsLimitsFit(Base):
    """The limits the lane's own tools write for opencode (oc-limits.sh deepseek-v41, then oc-deepseek-v41.py --limits
    for the OpenCode the box serves) pass the check behind the page's banner. The proxy measures no prompt on ds4-dfm-rs
    (keepalive-proxy.py, v6.73) and the engine's pool is its window, so that window is their whole budget: judged against
    92 % of it, both OpenCode's limits read "opencode asks for more than this engine can hold" on the reference box, the
    lane serving through its unit (2026-12-17)."""

    def written(self, major):
        pair = subprocess.run([str(REPO / "clients/oc-limits.sh"), "deepseek-v41"], capture_output=True, text=True,
                              check=True).stdout.split()
        got = subprocess.run([sys.executable, str(REPO / "clients/oc-deepseek-v41.py"), "--limits", pair[0], pair[1]],
                             capture_output=True, text=True, check=True, env=dict(os.environ, OC_MAJOR=major)).stdout
        return dict(zip(("context", "input", "output"), map(int, got.split())))

    def test_the_limits_its_tools_write_fit_for_either_opencode(self):
        home = Path(tempfile.mkdtemp(prefix="cockpit-deepseek-home-"))
        self.addCleanup(shutil.rmtree, home, True)
        (home / ".config/opencode").mkdir(parents=True)
        saved_home = os.environ.get("HOME")
        self.addCleanup(lambda: os.environ.__setitem__("HOME", saved_home) if saved_home else os.environ.pop("HOME", None))
        os.environ["HOME"] = str(home)
        self.addCleanup((self.box / "opencode.major").unlink, True)
        self.fake("run", lambda argv, **kw: "")          # the proxy's unit, whose ceiling the panel reads: none here
        self.fake("AUTOFIT", False)
        self.serving(U)
        with self.ck.STATE_LOCK:
            saved = self.ck.STATE.get("engine_info")
            self.ck.STATE["engine_info"] = {"data": self.ck.ds4_engine_info()}
        self.addCleanup(lambda: self.ck.STATE.__setitem__("engine_info", saved))
        for major, want in (("1", {"context": 435000, "input": 435000, "output": 64000}),
                            ("2", {"context": 519000, "input": 518000, "output": 64000})):
            with self.subTest(opencode=major):
                limit = self.written(major)
                self.assertEqual(limit, want)
                (home / ".config/opencode/opencode.json").write_text(json.dumps(
                    {"model": f"deepseek-v41/{SERVED}", "provider": {"deepseek-v41": {"models": {SERVED: {"limit": limit}}}}}))
                (self.box / "opencode.major").write_text(major + "\n")
                fit = self.ck.collect_opencode()["fit"]
                self.assertTrue(fit["ok"], fit)
                self.assertEqual((fit["pool"], fit["window"]), (524288, 524288))


class ItsCountersInTheWindow(unittest.TestCase):
    """engine_metrics.py reads ds4-dfm-rs's page: the requests by how they ended, its prompt tokens in their two kinds,
    its decoded tokens and its steps; no speed, which it does not time."""
    KEY = (U, "77")

    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("engine_metrics_deepseek_under_test", DASH / "engine_metrics.py")
        cls.em = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.em)

    def test_its_page_is_read_as_its_own(self):
        p = self.em.parse(metrics(inflight=1, completed=4, canceled=1, computed=1_000, cached=9_000, decoded=500, steps=200))
        self.assertEqual(p["engine"], "ds4")
        self.assertEqual((p["requests"], p["aborted"]), (4, 1))
        self.assertEqual((p["prompt"], p["cached"], p["generated"], p["ver"]), (10_000, 9_000, 500, 200))
        self.assertEqual((p["ttft_count"], p["itl_sum"], p["fwd"], p["q_count"]), (0, 0, 0, 0))
        g = self.em.parse_gauges(metrics(inflight=2, queued=1))
        self.assertEqual((g["queued"], g["running"], g["pool"]), (1, None, None))

    def test_the_window_counts_its_requests_and_says_no_speed(self):
        w = self.em.Window(300)
        w.add(1000, self.KEY, self.em.parse(metrics(completed=2, canceled=0, computed=1_000, cached=9_000, decoded=500,
                                                    steps=200)))
        w.add(1300, self.KEY, self.em.parse(metrics(completed=5, canceled=1, computed=3_000, cached=27_000, decoded=2_000,
                                                    steps=700)))
        s = w.stats(1300)
        self.assertEqual(s["engine"], "ds4")
        self.assertEqual((s["requests"], s["aborted"]), (3, 1))
        self.assertEqual((s["prompt_tokens"], s["cached_tokens"], s["generated_tokens"]), (20_000, 18_000, 1_500))
        self.assertAlmostEqual(s["reuse"], 0.9)
        # what a decode step gave: its tokens over its steps, as SGLang's accept length
        self.assertAlmostEqual(s["acc_len"], 1_500 / 500)
        self.assertEqual((s["prefill_tps"], s["decode_tps"], s["ttft_s"], s["queue_s"], s["idle_share"]),
                         (None, None, None, None, None))


class ItsOnePromptIsItsWindow(unittest.TestCase):
    """The page's "One prompt, at most" (and the engine panel's) took the proxy's 92 % of the pool on this lane too, and
    read "about 482K tokens" on the reference box (2026-12-17), where the proxy relays any prompt up to the window and
    the engine bounds it itself (keepalive-proxy.py, v6.73): its pool is its window, all of it for one prompt."""

    def limit(self, unit, target):
        return run(self, r"""
        const U = JSON.parse(JSON.stringify(UNITS));
        U.units['qwen38-sglang.service'] = {active: 'inactive', enabled: 'disabled'};
        U.units[%s] = {active: 'active', enabled: 'enabled'};
        feed({config: CONFIG, units: U, lifecycle: life({[%s]: eng('ready', {target: %s})})});
        F.pool = 524288; F.ceiling = 0; F.window = 524288;
        report({limit: singleLimit(), unit: (servingEngine() || [])[0] || null});
        """ % (json.dumps(unit), json.dumps(unit), json.dumps(target)))

    def test_one_prompt_may_take_its_whole_window(self):
        r = self.limit("qwen38-deepseek-v41.service", "deepseek-v41")
        self.assertEqual(r["unit"], "qwen38-deepseek-v41.service")
        self.assertEqual(r["limit"], 524288)

    def test_the_other_lanes_keep_the_proxys_share(self):
        r = self.limit("qwen38-qwen4-35b-fp8.service", "qwen4-35b-fp8")
        self.assertEqual(r["unit"], "qwen38-qwen4-35b-fp8.service")
        self.assertEqual(r["limit"], round(524288 * 0.92))


if __name__ == "__main__":
    unittest.main()
