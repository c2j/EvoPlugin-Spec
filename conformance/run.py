#!/usr/bin/env python3
"""EvoBuddy external plugin conformance harness.

Plays the host side of the stdio NDJSON protocol against a reference backend
(plugin.json + backend.command/args) and asserts the behavior every backend
must implement: handshake, capabilities, job.start events, error codes,
file-ref in both directions, host.action, shutdown and EOF flushing.

Usage:
  python3 conformance/run.py --all
  python3 conformance/run.py examples/rust examples/python
"""
import argparse
import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

INLINE_LIMIT = 1024 * 1024
HOST_CAPABILITIES = ["rpc.invoke", "event.emit", "host.action", "file.ref"]
REF_KEY = "$eb_file"


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def utf8_len(text):
    return len(text.encode("utf-8"))


class Backend:
    def __init__(self, root):
        self.root = Path(root).resolve()
        manifest = json.loads((self.root / "plugin.json").read_text(encoding="utf-8"))
        backend = manifest["backend"]
        self.command = (self.root / backend["command"]).resolve()
        self.args = list(backend.get("args", []))
        if not self.command.is_file():
            raise AssertionError(
                "backend.command is not a file: %s (build the example first)" % self.command
            )
        self.spool = Path(tempfile.mkdtemp(prefix="evoplugin-spool-"))
        self.data = Path(tempfile.mkdtemp(prefix="evoplugin-data-"))
        self.frames = queue.Queue()
        self.stderr_chunks = []
        self.proc = subprocess.Popen(
            [str(self.command)] + self.args,
            cwd=str(self.root),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=0,
        )
        self._reader = threading.Thread(target=self._pump_stdout, daemon=True)
        self._reader.start()
        self._err_reader = threading.Thread(target=self._pump_stderr, daemon=True)
        self._err_reader.start()

    def _pump_stdout(self):
        for raw in self.proc.stdout:
            text = raw.decode("utf-8", errors="replace").rstrip("\n")
            if not text.strip():
                continue
            frame = None
            parse_error = None
            try:
                parsed = json.loads(text)
                if isinstance(parsed, dict):
                    frame = parsed
                else:
                    parse_error = "stdout frame is not a JSON object"
            except ValueError as err:
                parse_error = "stdout line is not JSON: %s" % err
            self.frames.put((text, frame, parse_error))

    def _pump_stderr(self):
        for chunk in self.proc.stderr:
            self.stderr_chunks.append(chunk)

    def stderr_text(self):
        return b"".join(self.stderr_chunks).decode("utf-8", errors="replace")

    def send(self, frame):
        data = (compact(frame) + "\n").encode("utf-8")
        self.proc.stdin.write(data)
        self.proc.stdin.flush()

    def read_frame(self, timeout=15.0):
        try:
            text, frame, parse_error = self.frames.get(timeout=timeout)
        except queue.Empty:
            raise AssertionError(
                "timed out waiting for a frame; stderr=%r" % self.stderr_text()
            )
        if parse_error is not None:
            raise AssertionError("%s: %r" % (parse_error, text))
        return frame

    def wait_response(self, req_id, timeout=15.0):
        other = []
        deadline = time.time() + timeout
        while True:
            remaining = deadline - time.time()
            if remaining <= 0:
                raise AssertionError(
                    "timed out waiting for response id=%s; saw=%r stderr=%r"
                    % (req_id, other, self.stderr_text())
                )
            frame = self.read_frame(remaining)
            if frame.get("id") == req_id and ("result" in frame or "error" in frame):
                return frame, other
            other.append(frame)

    def close_stdin(self):
        try:
            self.proc.stdin.close()
        except OSError:
            pass

    def wait_exit(self, timeout=5.0):
        try:
            return self.proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            raise AssertionError(
                "process did not exit within %.1fs; stderr=%r" % (timeout, self.stderr_text())
            )

    def cleanup(self):
        if self.proc.poll() is None:
            self.proc.kill()
            try:
                self.proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                pass


def init_backend(backend):
    backend.send({
        "jsonrpc": "2.0",
        "id": 1,
        "method": "system.init",
        "params": {
            "data_dir": str(backend.data),
            "spool_dir": str(backend.spool),
            "inline_limit": INLINE_LIMIT,
            "host_version": "conformance",
            "protocol_version": 1,
            "capabilities": HOST_CAPABILITIES,
        },
    })
    resp, _ = backend.wait_response(1)
    if "error" in resp:
        raise AssertionError("system.init returned an error: %r" % resp)
    result = resp.get("result") or {}
    if result.get("supported_protocol") != 1:
        raise AssertionError("supported_protocol must be 1, got %r" % result)
    caps = result.get("capabilities")
    if not isinstance(caps, list) or sorted(caps) != sorted(HOST_CAPABILITIES):
        raise AssertionError("capabilities must be %r, got %r" % (HOST_CAPABILITIES, caps))
    return caps


def invoke(backend, req_id, cmd, args):
    backend.send({
        "jsonrpc": "2.0",
        "id": req_id,
        "method": "rpc.invoke",
        "params": {"cmd": cmd, "args": args},
    })
    return backend.wait_response(req_id, timeout=30.0)


def run_backend(root, log):
    root = Path(root).resolve()
    name = root.name

    # ---- Session 1: full protocol surface --------------------------------
    backend = Backend(root)
    try:
        caps = init_backend(backend)
        log("  handshake: protocol=1 capabilities=%s" % ",".join(caps))

        # job.start: immediate result, then four progress notifications.
        resp, _ = invoke(backend, 2, "job.start", {"name": "conformance"})
        if "error" in resp:
            raise AssertionError("job.start failed: %r" % resp)
        job_id = (resp.get("result") or {}).get("jobId")
        if not isinstance(job_id, str) or not job_id:
            raise AssertionError("job.start result.jobId missing: %r" % resp)
        pcts = []
        for _ in range(4):
            frame = backend.read_frame(timeout=5.0)
            if frame.get("method") != "event.emit":
                raise AssertionError("expected event.emit, got %r" % frame)
            params = frame.get("params") or {}
            if params.get("topic") != "job.progress":
                raise AssertionError("unexpected topic: %r" % frame)
            payload = params.get("payload") or {}
            if payload.get("jobId") != job_id or payload.get("name") != "conformance":
                raise AssertionError("unexpected progress payload: %r" % frame)
            pcts.append(payload.get("pct"))
        if pcts != [25, 50, 75, 100]:
            raise AssertionError("progress sequence must be 25/50/75/100, got %r" % pcts)
        log("  job.start: jobId=%s progress=%s" % (job_id, pcts))

        # Unknown command -> -32601.
        resp, _ = invoke(backend, 3, "no.such.cmd", {})
        err = resp.get("error") or {}
        if err.get("code") != -32601 or "unknown cmd" not in str(err.get("message", "")):
            raise AssertionError("unknown cmd must return -32601, got %r" % resp)

        # blob.echo: small inline args.
        small_args = {"blob": "hello"}
        resp, _ = invoke(backend, 4, "blob.echo", small_args)
        expected_small = utf8_len(compact(small_args))
        if resp.get("result") != {"bytes": expected_small, "spilled": False}:
            raise AssertionError("blob.echo inline mismatch: %r" % resp)
        log("  blob.echo: inline bytes=%d" % expected_small)

        # blob.echo: 4 MiB args arrive as a host->plugin $eb_file reference.
        big = 4 * 1024 * 1024
        args_text = compact({"blob": "a" * big})
        args_bytes = utf8_len(args_text)
        backend.spool.mkdir(parents=True, exist_ok=True)
        ref_file = backend.spool / "host-args.json"
        ref_file.write_bytes(args_text.encode("utf-8"))
        resp, _ = invoke(backend, 5, "blob.echo", {
            REF_KEY: {"path": str(ref_file), "bytes": args_bytes}
        })
        if resp.get("result") != {"bytes": args_bytes, "spilled": True}:
            raise AssertionError("blob.echo spilled mismatch: %r" % resp)
        if ref_file.exists():
            raise AssertionError("host->plugin reference must be deleted after read-once")
        log("  blob.echo: spilled bytes=%d (reference read once)" % args_bytes)

        # Bad references must answer -32602 without killing the channel.
        outside = backend.data / "outside.json"
        outside.write_bytes(b'{"x":1}')
        bad_refs = [
            ("outside spool", {REF_KEY: {"path": str(outside), "bytes": 7}}),
            ("wrong byte count", {REF_KEY: {"path": str(ref_file), "bytes": 999}}),
            ("malformed ref", {REF_KEY: {"bytes": 1}}),
        ]
        # Wrong-byte-count needs a file that exists; recreate after the read-once test.
        ref_file.write_bytes(b"12345")
        req_id = 6
        for label, args in bad_refs:
            resp, _ = invoke(backend, req_id, "blob.echo", args)
            err = resp.get("error") or {}
            if err.get("code") != -32602:
                raise AssertionError("%s must return -32602, got %r" % (label, resp))
            req_id += 1
        ref_file.unlink()
        log("  file-ref errors: outside spool / wrong bytes / malformed -> -32602")
        if backend.proc.poll() is not None:
            raise AssertionError("backend died after bad references: stderr=%r" % backend.stderr_text())

        # blob.generate: small result stays inline.
        resp, _ = invoke(backend, 9, "blob.generate", {"bytes": 1000})
        if resp.get("result") != {"blob": "a" * 1000}:
            raise AssertionError("blob.generate small result mismatch: %r" % resp)

        # blob.generate: 2 MiB result spills to a plugin->host $eb_file reference.
        wanted = 2 * 1024 * 1024
        expected_text = compact({"blob": "a" * wanted})
        expected_bytes = utf8_len(expected_text)
        resp, _ = invoke(backend, 10, "blob.generate", {"bytes": wanted})
        result = resp.get("result")
        if not isinstance(result, dict) or list(result.keys()) != [REF_KEY]:
            raise AssertionError("blob.generate large result must be a $eb_file ref: %r" % resp)
        ref = result[REF_KEY]
        spilled_path = Path(ref["path"])
        if not spilled_path.exists():
            raise AssertionError("spilled file missing: %s" % spilled_path)
        if ref.get("bytes") != expected_bytes or spilled_path.stat().st_size != expected_bytes:
            raise AssertionError(
                "spilled size mismatch: declared=%r actual=%d expected=%d"
                % (ref.get("bytes"), spilled_path.stat().st_size, expected_bytes)
            )
        real_spool = os.path.realpath(str(backend.spool))
        real_spilled = os.path.realpath(str(spilled_path))
        if not real_spilled.startswith(real_spool + os.sep):
            raise AssertionError("spilled file escaped spool: %s" % real_spilled)
        if json.loads(spilled_path.read_text(encoding="utf-8")) != {"blob": "a" * wanted}:
            raise AssertionError("spilled file content mismatch")
        spilled_path.unlink()
        log("  blob.generate: inline 1000B, spilled %dB (reference validated)" % expected_bytes)

        # action.jump / action.unknown: backend -> host notifications.
        resp, other = invoke(backend, 11, "action.jump", {})
        if resp.get("result") != {"ok": True}:
            raise AssertionError("action.jump response mismatch: %r" % resp)
        actions = [f for f in other if f.get("method") == "host.action"]
        if not any(
            (a.get("params") or {}).get("type") == "open_eb_action"
            and str((a.get("params") or {}).get("uri", "")).startswith("eb-action://workbench/")
            for a in actions
        ):
            raise AssertionError("action.jump must emit open_eb_action, got %r" % other)

        resp, other = invoke(backend, 12, "action.unknown", {})
        if resp.get("result") != {"ok": True}:
            raise AssertionError("action.unknown response mismatch: %r" % resp)
        actions = [f for f in other if f.get("method") == "host.action"]
        if not any((a.get("params") or {}).get("type") == "toast" for a in actions):
            raise AssertionError("action.unknown must emit type=toast, got %r" % other)
        log("  host.action: open_eb_action + unknown type emitted")

        # system.shutdown: respond, then exit 0.
        backend.send({"jsonrpc": "2.0", "id": 13, "method": "system.shutdown"})
        resp, _ = backend.wait_response(13)
        if resp.get("result") != {"ok": True}:
            raise AssertionError("system.shutdown response mismatch: %r" % resp)
        code = backend.wait_exit(5.0)
        if code != 0:
            raise AssertionError("shutdown exit code must be 0, got %r (stderr=%r)" % (code, backend.stderr_text()))
        log("  system.shutdown: exit 0")
    finally:
        backend.cleanup()

    # ---- Session 2: stdin EOF still flushes pending progress events ------
    backend = Backend(root)
    try:
        init_backend(backend)
        resp, _ = invoke(backend, 2, "job.start", {"name": "eof-flush"})
        if "error" in resp:
            raise AssertionError("job.start failed in EOF session: %r" % resp)
        backend.close_stdin()
        pcts = []
        for _ in range(4):
            frame = backend.read_frame(timeout=5.0)
            if frame.get("method") != "event.emit":
                raise AssertionError("EOF flush: expected event.emit, got %r" % frame)
            pcts.append(((frame.get("params") or {}).get("payload") or {}).get("pct"))
        if pcts != [25, 50, 75, 100]:
            raise AssertionError("EOF flush progress mismatch: %r" % pcts)
        code = backend.wait_exit(5.0)
        if code != 0:
            raise AssertionError("EOF exit code must be 0, got %r" % code)
        log("  stdin EOF: pending events flushed, exit 0")
    finally:
        backend.cleanup()

    return name


def discover_examples(root):
    examples = Path(root) / "examples"
    if not examples.is_dir():
        return []
    return sorted(p for p in examples.iterdir() if (p / "plugin.json").is_file())


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="*", help="example directories (each contains plugin.json)")
    parser.add_argument("--all", action="store_true", help="run every examples/* directory")
    args = parser.parse_args(argv)

    repo_root = Path(__file__).resolve().parent.parent
    targets = [Path(p) for p in args.paths]
    if args.all:
        targets.extend(discover_examples(repo_root))
    if not targets:
        parser.error("pass at least one example directory or --all")

    failed = []
    for target in targets:
        lines = []
        try:
            name = run_backend(target, lines.append)
            for line in lines:
                print("    %s" % line)
            print("PASS %s" % name)
        except Exception as err:  # noqa: BLE001 - harness reports every failure
            for line in lines:
                print("    %s" % line)
            print("FAIL %s: %s" % (target.name, err))
            failed.append(target.name)

    print("")
    if failed:
        print("conformance: %d/%d backend(s) failed: %s" % (len(failed), len(targets), ", ".join(failed)))
        return 1
    print("conformance: %d/%d backend(s) passed" % (len(targets), len(targets)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
