import json
import os
import pathlib
import subprocess
import sys

tree, held, task = sys.argv[1:]
module = pathlib.Path(held, f"held_{task}.py")
if not module.exists():
    print(f"no acceptance check for task {task!r}")
    sys.exit(1)
expected = module.read_text().count("def test_")
driver = """
import json, sys, unittest
suite = unittest.defaultTestLoader.loadTestsFromName(sys.argv[1])
result = unittest.TestResult()
suite.run(result)
print("RESULT " + json.dumps({"run": result.testsRun, "skipped": len(result.skipped),
      "failed": sorted({str(t).split()[0] for t, _ in result.failures + result.errors})}))
"""
env = {"PATH": os.environ["PATH"], "HOME": "/tmp", "PYTHONPATH": f"{tree}:{held}", "PYTHONDONTWRITEBYTECODE": "1"}
done = subprocess.run([sys.executable, "-c", driver, f"held_{task}"], cwd=tree, env=env, capture_output=True, text=True, timeout=300)
lines = [l for l in done.stdout.splitlines() if l.startswith("RESULT ")]
result = json.loads(lines[-1][7:]) if len(lines) == 1 else {"run": 0, "skipped": 0, "failed": ["no result"]}
accepted = done.returncode == 0 and result == {"run": expected, "skipped": 0, "failed": []}
print(json.dumps({"task": task, "expected": expected, **result, "accepted": accepted}))
sys.exit(not accepted)
