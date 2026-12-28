import hashlib
import json
import multiprocessing
import os
import pathlib
import sys
import time

start, seconds, gigabytes = float(sys.argv[1]), float(sys.argv[2]), int(sys.argv[3])


def work(_):
    block, count, end = bytes(1 << 20), 0, time.time() + seconds
    while time.time() < end:
        hashlib.sha256(block).digest()
        count += 1
    return count


late = max(0, time.time() - start)
time.sleep(max(0, start - time.time()))
began = time.time()
held = [bytearray(os.urandom(1 << 20) * 1024) for _ in range(gigabytes)]
with multiprocessing.Pool(os.cpu_count()) as pool:
    counts = pool.map(work, range(os.cpu_count()))
print("Capacity: " + json.dumps({"boot": pathlib.Path("/proc/sys/kernel/random/boot_id").read_text().strip(), "cores": os.cpu_count(),
      "late": round(late, 1), "began": round(began, 1), "ended": round(time.time(), 1), "megabytes_hashed": sum(counts), "gigabytes_held": len(held)}))
