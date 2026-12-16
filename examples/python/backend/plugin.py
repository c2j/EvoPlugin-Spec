#!/usr/bin/env python3
# EvoBuddy external plugin reference backend — Python 3 (3.9+, stdlib only).
# Contract: plugin.json + stdio NDJSON / JSON-RPC 2.0. See ../../../spec/plugin-protocol.md.
import json
import os
import sys
import threading
import time

REF_KEY = "$eb_file"
CAPABILITIES = ["rpc.invoke", "event.emit", "host.action", "file.ref"]
PROGRESS_PCTS = [25, 50, 75, 100]
PROGRESS_DELAY_S = 0.4

_write_lock = threading.Lock()
_workers = []
_workers_lock = threading.Lock()


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def write_frame(frame):
    line = compact(frame) + "\n"
    with _write_lock:
        sys.stdout.write(line)
        sys.stdout.flush()


def respond(req_id, result):
    write_frame({"jsonrpc": "2.0", "id": req_id, "result": result})


def respond_error(req_id, code, message):
    write_frame({"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}})


def host_action(params):
    write_frame({"jsonrpc": "2.0", "method": "host.action", "params": params})


def has_ref(value):
    if isinstance(value, list):
        return any(has_ref(item) for item in value)
    if isinstance(value, dict):
        return REF_KEY in value or any(has_ref(member) for member in value.values())
    return False


def read_ref(spool_dir, members):
    body = members.get(REF_KEY)
    if not isinstance(body, dict):
        raise ValueError("malformed $eb_file reference")
    path = body.get("path")
    if not isinstance(path, str):
        raise ValueError("malformed $eb_file reference: no path")
    size = body.get("bytes")
    if not isinstance(size, int) or isinstance(size, bool) or size < 0:
        raise ValueError("malformed $eb_file reference: no bytes")
    try:
        root = os.path.realpath(spool_dir)
    except OSError as err:
        raise ValueError("spool dir is unusable: %s" % err)
    try:
        full = os.path.realpath(path)
    except OSError as err:
        raise ValueError("cannot resolve %s: %s" % (path, err))
    if full != root and not full.startswith(root + os.sep):
        raise ValueError("%s is outside the spool dir" % path)
    if not os.path.isfile(full) or os.path.getsize(full) != size:
        raise ValueError("%s is not the declared %d bytes" % (path, size))
    try:
        with open(full, "r", encoding="utf-8") as handle:
            text = handle.read()
    except OSError as err:
        raise ValueError("cannot read %s: %s" % (path, err))
    try:
        value = json.loads(text)
    except ValueError as err:
        raise ValueError("%s is not JSON: %s" % (path, err))
    try:
        os.remove(full)
    except OSError as err:
        raise ValueError("cannot remove %s: %s" % (path, err))
    return value


def resolve_refs(spool_dir, value):
    if isinstance(value, list):
        return [resolve_refs(spool_dir, item) for item in value]
    if isinstance(value, dict):
        if REF_KEY in value:
            return read_ref(spool_dir, value)
        return {key: resolve_refs(spool_dir, member) for key, member in value.items()}
    return value


def spill(spool_dir, inline_limit, value):
    text = compact(value)
    size = len(text.encode("utf-8"))
    if size <= inline_limit:
        return value
    os.makedirs(spool_dir, exist_ok=True)
    path = os.path.join(spool_dir, "plugin-%d-%d.json" % (os.getpid(), time.time_ns()))
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return {REF_KEY: {"path": path, "bytes": size}}


def start_progress_job(job_id, name):
    def run():
        for pct in PROGRESS_PCTS:
            time.sleep(PROGRESS_DELAY_S)
            write_frame({
                "jsonrpc": "2.0",
                "method": "event.emit",
                "params": {
                    "topic": "job.progress",
                    "payload": {"jobId": job_id, "name": name, "pct": pct},
                },
            })

    worker = threading.Thread(target=run, daemon=True)
    with _workers_lock:
        _workers.append(worker)
    worker.start()


def wait_for_workers():
    with _workers_lock:
        pending = list(_workers)
    for worker in pending:
        worker.join()


def handle_line(line, state):
    try:
        req = json.loads(line)
    except ValueError:
        return False
    if not isinstance(req, dict):
        return False
    has_id = "id" in req
    req_id = req.get("id")
    method = req.get("method") if isinstance(req.get("method"), str) else ""
    params = req.get("params") if isinstance(req.get("params"), dict) else {}

    if method == "system.init":
        if isinstance(params.get("spool_dir"), str):
            state["spool_dir"] = params["spool_dir"]
        if isinstance(params.get("inline_limit"), int) and not isinstance(params.get("inline_limit"), bool):
            state["inline_limit"] = params["inline_limit"]
        if has_id:
            respond(req_id, {
                "ok": True,
                "supported_protocol": 1,
                "capabilities": CAPABILITIES,
            })
        return False

    if method == "rpc.invoke":
        cmd = params.get("cmd") if isinstance(params.get("cmd"), str) else ""
        raw_args = params.get("args")
        spilled = has_ref(raw_args)
        try:
            args = resolve_refs(state["spool_dir"], raw_args)
        except ValueError as err:
            if has_id:
                respond_error(req_id, -32602, str(err))
            return False
        args_obj = args if isinstance(args, dict) else {}
        if cmd == "job.start":
            name = args_obj["name"] if isinstance(args_obj.get("name"), str) else "demo"
            job_id = "JOB_%d" % os.getpid()
            if has_id:
                respond(req_id, {"jobId": job_id})
            start_progress_job(job_id, name)
        elif cmd == "blob.echo":
            size = len(compact(args).encode("utf-8"))
            if has_id:
                respond(req_id, {"bytes": size, "spilled": spilled})
        elif cmd == "blob.generate":
            wanted = args_obj.get("bytes")
            if not isinstance(wanted, int) or isinstance(wanted, bool) or wanted < 0:
                wanted = 12 * 1024 * 1024
            payload = {"blob": "a" * wanted}
            try:
                result = spill(state["spool_dir"], state["inline_limit"], payload)
                if has_id:
                    respond(req_id, result)
            except OSError as err:
                if has_id:
                    respond_error(req_id, -32603, str(err))
        elif cmd == "action.jump":
            host_action({
                "type": "open_eb_action",
                "uri": "eb-action://workbench/hello-workbench?from=backend",
            })
            if has_id:
                respond(req_id, {"ok": True})
        elif cmd == "action.unknown":
            host_action({"type": "toast", "text": "宿主不认这个动作"})
            if has_id:
                respond(req_id, {"ok": True})
        else:
            if has_id:
                respond_error(req_id, -32601, "unknown cmd: %s" % cmd)
        return False

    if method == "system.shutdown":
        if has_id:
            respond(req_id, {"ok": True})
        return True
    return False


def main():
    try:
        sys.stdin.reconfigure(encoding="utf-8")
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    except AttributeError:
        pass
    state = {"spool_dir": "", "inline_limit": 1024 * 1024}
    for line in sys.stdin:
        if not line.strip():
            continue
        if handle_line(line, state):
            break
    wait_for_workers()


if __name__ == "__main__":
    main()
