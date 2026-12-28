import re
import subprocess
import sys

base, head = sys.argv[1:]
git = lambda *a: subprocess.run(["git", *a], check=True, capture_output=True, text=True).stdout
changed = git("diff", "--name-only", f"{base}...{head}").splitlines()
problems = [f"path not allowed: {p}" for p in changed if not re.fullmatch(r"(stockroom|tests)/[\w/]+\.py", p)]
removed = git("diff", "--name-only", "--diff-filter=D", f"{base}...{head}").splitlines()
problems += [f"file removed: {p}" for p in removed]
if re.search(r"(?im)^(co-authored-by|claude-session|generated (with|by)):?", git("log", "--format=%B", f"{base}..{head}")):
    print("note: commit messages contain attribution; the landed commit does not")
if not changed:
    problems.append("no change")
print("\n".join(problems) or "policy ok")
sys.exit(bool(problems))
