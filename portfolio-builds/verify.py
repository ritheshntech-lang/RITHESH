"""Run each laboratory's unittest suite in a separate subprocess."""
from pathlib import Path
import subprocess
import sys

LABS = (
    "support-copilot",
    "webhook-gateway",
    "mcp-docs",
    "llm-gateway",
    "incident-triage",
    "secure-release",
    "serving-benchmark",
    "ticket-classifier",
)


def main() -> int:
    failed = []
    root = Path(__file__).resolve().parent
    selections = tuple(sys.argv[1:]) or LABS
    if set(selections) - set(LABS):
        print(f"Use one or more known labs: {', '.join(LABS)}", file=sys.stderr)
        return 2
    for name in selections:
        cwd = root / name
        print(f"\n=== {name} ===", flush=True)
        if not any(cwd.glob("**/test*.py")):
            failed.append(name)
            print("No tests found.", file=sys.stderr)
            continue
        start = "tests" if (cwd / "tests").is_dir() else "."
        result = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", start, "-v"], cwd=cwd, check=False)
        if result.returncode:
            failed.append(name)
    print("\nFailed: " + ", ".join(failed) if failed else "\nAll selected suites passed.")
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
