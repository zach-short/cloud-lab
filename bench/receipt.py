import json
import os
import pathlib

usage, models = {}, set()
seen = set()
for log in pathlib.Path.home().glob(".claude/projects/**/*.jsonl"):
    for line in log.read_text(errors="replace").splitlines():
        try:
            message = json.loads(line).get("message") or {}
        except ValueError:
            continue
        if not isinstance(message, dict) or not message.get("usage") or message.get("id") in seen:
            continue
        seen.add(message.get("id"))
        models.add(message.get("model"))
        for key in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"):
            usage[key] = usage.get(key, 0) + (message["usage"].get(key) or 0)
boot = pathlib.Path("/proc/sys/kernel/random/boot_id").read_text().strip()
memory = int(pathlib.Path("/proc/meminfo").read_text().split()[1]) // 1024
print("Receipt: " + json.dumps({"boot": boot, "cores": os.cpu_count(), "memory_mb": memory, "requests": len(seen),
                                "models": sorted(m for m in models if m), **usage}))
