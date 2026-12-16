package dev.evoplugin;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.io.PrintWriter;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CopyOnWriteArrayList;

/**
 * EvoBuddy external plugin reference backend — Java 17+ (zero dependencies).
 * Contract: plugin.json + stdio NDJSON / JSON-RPC 2.0. See ../../../spec/plugin-protocol.md.
 */
public final class Plugin {
    private static final String REF_KEY = "$eb_file";
    private static final List<String> CAPABILITIES =
            List.of("rpc.invoke", "event.emit", "host.action", "file.ref");
    private static final int[] PROGRESS_PCTS = {25, 50, 75, 100};
    private static final long PROGRESS_DELAY_MS = 400L;
    private static final long DEFAULT_INLINE_LIMIT = 1024L * 1024L;
    private static final long DEFAULT_BLOB_BYTES = 12L * 1024L * 1024L;

    private static final PrintWriter OUT =
            new PrintWriter(new OutputStreamWriter(System.out, StandardCharsets.UTF_8), false);
    private static final List<Thread> WORKERS = new CopyOnWriteArrayList<>();

    private static Path spoolDir = Paths.get("");
    private static long inlineLimit = DEFAULT_INLINE_LIMIT;

    public static void main(String[] args) {
        // argv (--stdio) is informational; the channel is always stdin/stdout.
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        try {
            String line;
            while ((line = in.readLine()) != null) {
                if (line.trim().isEmpty()) {
                    continue;
                }
                if (handleLine(line)) {
                    break;
                }
            }
        } catch (IOException ignored) {
            // Closed pipe: fall through and flush pending progress workers.
        }
        waitForWorkers();
    }

    private static boolean handleLine(String line) {
        Object parsed;
        try {
            parsed = Json.parse(line);
        } catch (RuntimeException err) {
            return false;
        }
        Map<String, Object> req = asObject(parsed);
        if (req == null) {
            return false;
        }
        boolean hasId = req.containsKey("id");
        Object id = req.get("id");
        String method = req.get("method") instanceof String s ? s : "";
        Map<String, Object> params = asObject(req.get("params"));
        if (params == null) {
            params = new LinkedHashMap<>();
        }

        if (method.equals("system.init")) {
            if (params.get("spool_dir") instanceof String dir) {
                spoolDir = Paths.get(dir);
            }
            if (params.get("inline_limit") instanceof Number limit) {
                inlineLimit = limit.longValue();
            }
            if (hasId) {
                writeFrame(map(
                        "jsonrpc", "2.0",
                        "id", id,
                        "result", map(
                                "ok", true,
                                "supported_protocol", 1,
                                "capabilities", new ArrayList<>(CAPABILITIES))));
            }
            return false;
        }

        if (method.equals("rpc.invoke")) {
            String cmd = params.get("cmd") instanceof String s ? s : "";
            Object rawArgs = params.get("args");
            boolean spilled = hasRef(rawArgs);
            Object args;
            try {
                args = resolveRefs(rawArgs);
            } catch (RuntimeException err) {
                if (hasId) {
                    respondError(id, -32602, err.getMessage());
                }
                return false;
            }
            Map<String, Object> argsObj = asObject(args);
            if (argsObj == null) {
                argsObj = new LinkedHashMap<>();
            }
            switch (cmd) {
                case "job.start" -> {
                    String name = argsObj.get("name") instanceof String s ? s : "demo";
                    String jobId = "JOB_" + ProcessHandle.current().pid();
                    if (hasId) {
                        writeFrame(map("jsonrpc", "2.0", "id", id, "result", map("jobId", jobId)));
                    }
                    startProgressJob(jobId, name);
                }
                case "blob.echo" -> {
                    long bytes = Json.stringify(args).getBytes(StandardCharsets.UTF_8).length;
                    if (hasId) {
                        writeFrame(map(
                                "jsonrpc", "2.0",
                                "id", id,
                                "result", map("bytes", bytes, "spilled", spilled)));
                    }
                }
                case "blob.generate" -> {
                    long wanted = argsObj.get("bytes") instanceof Number n ? n.longValue() : DEFAULT_BLOB_BYTES;
                    Map<String, Object> payload = map("blob", "a".repeat((int) wanted));
                    try {
                        Object result = spill(payload);
                        if (hasId) {
                            writeFrame(map("jsonrpc", "2.0", "id", id, "result", result));
                        }
                    } catch (RuntimeException err) {
                        if (hasId) {
                            respondError(id, -32603, err.getMessage());
                        }
                    }
                }
                case "action.jump" -> {
                    writeFrame(map(
                            "jsonrpc", "2.0",
                            "method", "host.action",
                            "params", map(
                                    "type", "open_eb_action",
                                    "uri", "eb-action://workbench/hello-workbench?from=backend")));
                    if (hasId) {
                        writeFrame(map("jsonrpc", "2.0", "id", id, "result", map("ok", true)));
                    }
                }
                case "action.unknown" -> {
                    writeFrame(map(
                            "jsonrpc", "2.0",
                            "method", "host.action",
                            "params", map("type", "toast", "text", "宿主不认这个动作")));
                    if (hasId) {
                        writeFrame(map("jsonrpc", "2.0", "id", id, "result", map("ok", true)));
                    }
                }
                default -> {
                    if (hasId) {
                        respondError(id, -32601, "unknown cmd: " + cmd);
                    }
                }
            }
            return false;
        }

        if (method.equals("system.shutdown")) {
            if (hasId) {
                writeFrame(map("jsonrpc", "2.0", "id", id, "result", map("ok", true)));
            }
            return true;
        }
        return false;
    }

    private static void startProgressJob(String jobId, String name) {
        Thread worker = new Thread(() -> {
            for (int pct : PROGRESS_PCTS) {
                try {
                    Thread.sleep(PROGRESS_DELAY_MS);
                } catch (InterruptedException err) {
                    Thread.currentThread().interrupt();
                    return;
                }
                writeFrame(map(
                        "jsonrpc", "2.0",
                        "method", "event.emit",
                        "params", map(
                                "topic", "job.progress",
                                "payload", map("jobId", jobId, "name", name, "pct", pct))));
            }
        });
        WORKERS.add(worker);
        worker.start();
    }

    private static void waitForWorkers() {
        for (Thread worker : WORKERS) {
            try {
                worker.join();
            } catch (InterruptedException err) {
                Thread.currentThread().interrupt();
                return;
            }
        }
    }

    private static void respondError(Object id, int code, String message) {
        writeFrame(map(
                "jsonrpc", "2.0",
                "id", id,
                "error", map("code", code, "message", message)));
    }

    private static void writeFrame(Map<String, Object> frame) {
        String line = Json.stringify(frame);
        synchronized (OUT) {
            OUT.print(line);
            OUT.print('\n');
            OUT.flush();
        }
    }

    private static boolean hasRef(Object value) {
        if (value instanceof List<?> list) {
            for (Object item : list) {
                if (hasRef(item)) {
                    return true;
                }
            }
            return false;
        }
        Map<String, Object> map = asObject(value);
        if (map != null) {
            if (map.containsKey(REF_KEY)) {
                return true;
            }
            for (Object member : map.values()) {
                if (hasRef(member)) {
                    return true;
                }
            }
        }
        return false;
    }

    private static Object resolveRefs(Object value) {
        if (value instanceof List<?> list) {
            List<Object> resolved = new ArrayList<>(list.size());
            for (Object item : list) {
                resolved.add(resolveRefs(item));
            }
            return resolved;
        }
        Map<String, Object> map = asObject(value);
        if (map != null) {
            if (map.containsKey(REF_KEY)) {
                return readRef(map);
            }
            Map<String, Object> resolved = new LinkedHashMap<>();
            for (Map.Entry<String, Object> entry : map.entrySet()) {
                resolved.put(entry.getKey(), resolveRefs(entry.getValue()));
            }
            return resolved;
        }
        return value;
    }

    private static Object readRef(Map<String, Object> members) {
        Map<String, Object> body = asObject(members.get(REF_KEY));
        if (body == null) {
            throw new IllegalArgumentException("malformed $eb_file reference");
        }
        if (!(body.get("path") instanceof String rawPath)) {
            throw new IllegalArgumentException("malformed $eb_file reference: no path");
        }
        if (!(body.get("bytes") instanceof Number declaredNumber)) {
            throw new IllegalArgumentException("malformed $eb_file reference: no bytes");
        }
        long declared = declaredNumber.longValue();
        Path root;
        try {
            root = spoolDir.toRealPath();
        } catch (IOException err) {
            throw new IllegalArgumentException("spool dir is unusable: " + err.getMessage());
        }
        Path full;
        try {
            full = Paths.get(rawPath).toRealPath();
        } catch (IOException | RuntimeException err) {
            throw new IllegalArgumentException("cannot resolve " + rawPath + ": " + err.getMessage());
        }
        if (!full.startsWith(root)) {
            throw new IllegalArgumentException(rawPath + " is outside the spool dir");
        }
        try {
            if (!Files.isRegularFile(full) || Files.size(full) != declared) {
                throw new IllegalArgumentException(rawPath + " is not the declared " + declared + " bytes");
            }
            String text = Files.readString(full, StandardCharsets.UTF_8);
            Object value;
            try {
                value = Json.parse(text);
            } catch (RuntimeException err) {
                throw new IllegalArgumentException(rawPath + " is not JSON: " + err.getMessage());
            }
            Files.delete(full);
            return value;
        } catch (IOException err) {
            throw new IllegalArgumentException("cannot read " + rawPath + ": " + err.getMessage());
        }
    }

    private static Object spill(Map<String, Object> value) {
        String text = Json.stringify(value);
        long bytes = text.getBytes(StandardCharsets.UTF_8).length;
        if (bytes <= inlineLimit) {
            return value;
        }
        try {
            Files.createDirectories(spoolDir);
            Path file = spoolDir.resolve(
                    "plugin-" + ProcessHandle.current().pid() + "-" + System.nanoTime() + ".json");
            Files.write(file, text.getBytes(StandardCharsets.UTF_8));
            return map(REF_KEY, map("path", file.toString(), "bytes", bytes));
        } catch (IOException err) {
            throw new IllegalStateException("cannot spill payload: " + err.getMessage());
        }
    }

    @SuppressWarnings("unchecked")
    private static Map<String, Object> asObject(Object value) {
        return value instanceof Map ? (Map<String, Object>) value : null;
    }

    private static Map<String, Object> map(Object... pairs) {
        Map<String, Object> out = new LinkedHashMap<>();
        for (int i = 0; i + 1 < pairs.length; i += 2) {
            out.put((String) pairs[i], pairs[i + 1]);
        }
        return out;
    }
}
