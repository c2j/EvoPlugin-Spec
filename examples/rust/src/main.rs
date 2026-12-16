use serde_json::{json, Map, Value};
use std::fs;
use std::io::{self, BufRead, Write};
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, SystemTime};

/// The one member key that marks a file reference.
const REF_KEY: &str = "$eb_file";

fn write_frame(out: &Arc<Mutex<io::Stdout>>, frame: Value) {
    let mut guard = out.lock().unwrap();
    let _ = writeln!(guard, "{}", frame);
    let _ = guard.flush();
}

fn has_ref(value: &Value) -> bool {
    match value {
        Value::Object(members) => {
            members.contains_key(REF_KEY) || members.values().any(has_ref)
        }
        Value::Array(items) => items.iter().any(has_ref),
        _ => false,
    }
}

/// Claim every `{"$eb_file": {...}}` reference in `value`. The path must stay
/// inside the spool dir the host handed us and must be exactly the declared
/// length — a half-written file is refused, not parsed. A reference is read
/// once: the file is deleted here.
fn resolve_refs(spool: &Path, value: Value) -> Result<Value, String> {
    match value {
        Value::Object(members) => {
            if members.contains_key(REF_KEY) {
                return read_ref(spool, &members);
            }
            let mut resolved = Map::new();
            for (key, member) in members {
                resolved.insert(key, resolve_refs(spool, member)?);
            }
            Ok(Value::Object(resolved))
        }
        Value::Array(items) => items
            .into_iter()
            .map(|item| resolve_refs(spool, item))
            .collect::<Result<Vec<_>, _>>()
            .map(Value::Array),
        other => Ok(other),
    }
}

fn read_ref(spool: &Path, members: &Map<String, Value>) -> Result<Value, String> {
    let body = members
        .get(REF_KEY)
        .and_then(Value::as_object)
        .ok_or("malformed $eb_file reference")?;
    let path = body
        .get("path")
        .and_then(Value::as_str)
        .ok_or("malformed $eb_file reference: no path")?;
    let bytes = body
        .get("bytes")
        .and_then(Value::as_u64)
        .ok_or("malformed $eb_file reference: no bytes")?;
    let root = spool
        .canonicalize()
        .map_err(|e| format!("spool dir is unusable: {e}"))?;
    let full = Path::new(path)
        .canonicalize()
        .map_err(|e| format!("cannot resolve {path}: {e}"))?;
    if !full.starts_with(&root) {
        return Err(format!("{path} is outside the spool dir"));
    }
    let meta = fs::metadata(&full).map_err(|e| format!("cannot stat {path}: {e}"))?;
    if !meta.is_file() || meta.len() != bytes {
        return Err(format!("{path} is not the declared {bytes} bytes"));
    }
    let text = fs::read_to_string(&full).map_err(|e| format!("cannot read {path}: {e}"))?;
    let value: Value =
        serde_json::from_str(&text).map_err(|e| format!("{path} is not JSON: {e}"))?;
    fs::remove_file(&full).map_err(|e| format!("cannot remove {path}: {e}"))?;
    Ok(value)
}

/// Keep small payloads inline; spill anything above the host's inline limit
/// into the spool dir and answer with the reference that stands in for it.
fn spill(spool: &Path, inline_limit: usize, value: Value) -> Result<Value, String> {
    let text = serde_json::to_string(&value).map_err(|e| e.to_string())?;
    if text.len() <= inline_limit {
        return Ok(value);
    }
    fs::create_dir_all(spool).map_err(|e| format!("cannot create {}: {e}", spool.display()))?;
    let nanos = SystemTime::now()
        .duration_since(SystemTime::UNIX_EPOCH)
        .map(|elapsed| elapsed.as_nanos())
        .unwrap_or_default();
    let path = spool.join(format!("plugin-{}-{nanos}.json", std::process::id()));
    fs::write(&path, text.as_bytes())
        .map_err(|e| format!("cannot write {}: {e}", path.display()))?;
    Ok(json!({ REF_KEY: { "path": path, "bytes": text.len() } }))
}

fn main() {
    let stdout = Arc::new(Mutex::new(io::stdout()));
    let stdin = io::stdin();
    let mut workers: Vec<thread::JoinHandle<()>> = Vec::new();
    let mut spool_dir = PathBuf::new();
    let mut inline_limit = 1024 * 1024;

    for line in stdin.lock().lines().map_while(Result::ok) {
        if line.trim().is_empty() {
            continue;
        }
        let req: Value = match serde_json::from_str(&line) {
            Ok(v) => v,
            Err(_) => continue,
        };
        let id = req.get("id").cloned();
        let method = req.get("method").and_then(|v| v.as_str()).unwrap_or("");

        match method {
            "system.init" => {
                if let Some(dir) = req["params"]["spool_dir"].as_str() {
                    spool_dir = PathBuf::from(dir);
                }
                if let Some(limit) = req["params"]["inline_limit"].as_u64() {
                    inline_limit = limit as usize;
                }
                if let Some(id) = id {
                    write_frame(
                        &stdout,
                        json!({
                            "jsonrpc": "2.0", "id": id,
                            "result": {
                                "ok": true,
                                "supported_protocol": 1,
                                // What this backend actually implements. The
                                // host intersects this list with its own, so a
                                // capability left out here is not offered there.
                                // The SSE channel is host-side, so it is not a
                                // plugin capability and is not claimed.
                                "capabilities": [
                                    "rpc.invoke",
                                    "event.emit",
                                    "host.action",
                                    "file.ref"
                                ]
                            }
                        }),
                    );
                }
            }
            "rpc.invoke" => {
                let cmd = req["params"]["cmd"].as_str().unwrap_or("");
                // Args may arrive as a file reference; claim them before
                // dispatching so every command sees plain JSON.
                let raw_args = req["params"]["args"].clone();
                let spilled = has_ref(&raw_args);
                let args = match resolve_refs(&spool_dir, raw_args) {
                    Ok(args) => args,
                    Err(message) => {
                        if let Some(id) = id {
                            write_frame(
                                &stdout,
                                json!({
                                    "jsonrpc": "2.0", "id": id,
                                    "error": { "code": -32602, "message": message }
                                }),
                            );
                        }
                        continue;
                    }
                };
                match cmd {
                    "job.start" => {
                        let task_name = args["name"].as_str().unwrap_or("demo");
                        let job_id = format!("JOB_{}", std::process::id());
                        if let Some(id) = id {
                            write_frame(
                                &stdout,
                                json!({
                                    "jsonrpc": "2.0", "id": id,
                                    "result": { "jobId": job_id }
                                }),
                            );
                        }
                        let out_bg = Arc::clone(&stdout);
                        let name_owned = task_name.to_string();
                        workers.push(thread::spawn(move || {
                            for pct in [25, 50, 75, 100] {
                                thread::sleep(Duration::from_millis(400));
                                write_frame(
                                    &out_bg,
                                    json!({
                                        "jsonrpc": "2.0",
                                        "method": "event.emit",
                                        "params": {
                                            "topic": "job.progress",
                                            "payload": { "jobId": job_id, "name": name_owned, "pct": pct }
                                        }
                                    }),
                                );
                            }
                        }));
                    }
                    "blob.echo" => {
                        // Proves the host→plugin direction: report how the args
                        // arrived and how big they were once inlined.
                        let bytes = serde_json::to_string(&args).map(|s| s.len()).unwrap_or(0);
                        if let Some(id) = id {
                            write_frame(
                                &stdout,
                                json!({
                                    "jsonrpc": "2.0", "id": id,
                                    "result": { "bytes": bytes, "spilled": spilled }
                                }),
                            );
                        }
                    }
                    "blob.generate" => {
                        // Proves the plugin→host direction: a result larger
                        // than the 8 MiB frame limit still crosses the pipe.
                        let wanted = args["bytes"].as_u64().unwrap_or(12 * 1024 * 1024) as usize;
                        let payload = json!({ "blob": "a".repeat(wanted) });
                        match spill(&spool_dir, inline_limit, payload) {
                            Ok(result) => {
                                if let Some(id) = id {
                                    write_frame(
                                        &stdout,
                                        json!({ "jsonrpc": "2.0", "id": id, "result": result }),
                                    );
                                }
                            }
                            Err(message) => {
                                if let Some(id) = id {
                                    write_frame(
                                        &stdout,
                                        json!({
                                            "jsonrpc": "2.0", "id": id,
                                            "error": { "code": -32603, "message": message }
                                        }),
                                    );
                                }
                            }
                        }
                    }
                    "action.jump" => {
                        // Backend → host: the same `open_eb_action` the page
                        // bridge posts, so the shell routes it identically.
                        write_frame(
                            &stdout,
                            json!({
                                "jsonrpc": "2.0",
                                "method": "host.action",
                                "params": {
                                    "type": "open_eb_action",
                                    "uri": "eb-action://workbench/hello-workbench?from=backend"
                                }
                            }),
                        );
                        if let Some(id) = id {
                            write_frame(
                                &stdout,
                                json!({ "jsonrpc": "2.0", "id": id, "result": { "ok": true } }),
                            );
                        }
                    }
                    "action.unknown" => {
                        // Deliberately outside the announced type set: the host
                        // must answer with a plugin.action_rejected event.
                        write_frame(
                            &stdout,
                            json!({
                                "jsonrpc": "2.0",
                                "method": "host.action",
                                "params": { "type": "toast", "text": "宿主不认这个动作" }
                            }),
                        );
                        if let Some(id) = id {
                            write_frame(
                                &stdout,
                                json!({ "jsonrpc": "2.0", "id": id, "result": { "ok": true } }),
                            );
                        }
                    }
                    _ => {
                        if let Some(id) = id {
                            write_frame(
                                &stdout,
                                json!({
                                    "jsonrpc": "2.0", "id": id,
                                    "error": { "code": -32601, "message": format!("unknown cmd: {cmd}") }
                                }),
                            );
                        }
                    }
                }
            }
            "system.shutdown" => {
                if let Some(id) = id {
                    write_frame(
                        &stdout,
                        json!({ "jsonrpc": "2.0", "id": id, "result": { "ok": true } }),
                    );
                }
                break;
            }
            _ => {}
        }
    }
    // stdin EOF / shutdown: join progress workers so nothing outlives us.
    for worker in workers.drain(..) {
        let _ = worker.join();
    }
}
