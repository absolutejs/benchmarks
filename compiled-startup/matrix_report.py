"""Collect only test names, counts and route outcomes from local logs."""
from pathlib import Path
import json
import re
import sys

FRAMEWORKS = ("react", "vue", "svelte", "angular", "html", "htmx")


def suites(root):
    cases = {}
    for line in (root/"results").read_text().splitlines():
        name, status, *counts = line.split()
        if status != "0" or len(counts)%2 or name in cases:
            raise ValueError(line)
        row = dict(zip(counts[1::2], map(int, counts[::2])))
        if row.get("fail") != 0 or not row.get("pass"):
            raise ValueError(line)
        cases[name] = row
    return cases


def browser(log):
    results = {}
    mode = None
    for line in log.read_text().splitlines():
        if line.startswith("Testing "):
            mode = line.split()[1]
            if mode in results:
                raise ValueError(mode)
            results[mode] = dict(browser={}, invalid_fetch=False, server_exit=False)
        elif mode:
            row = results[mode]
            if "fetch() URL is invalid" in line:
                row["invalid_fetch"] = True
            if "Server exited with code 1" in line:
                row["server_exit"] = True
            name, _, status = line.partition(" ")
            if name not in FRAMEWORKS:
                continue
            if name in row["browser"]:
                raise ValueError(name)
            if status == "passed":
                outcome = "passed"
            elif status.startswith("TimeoutError:"):
                outcome = "effect_orphan" if "effect_orphan" in status else "timeout"
            else:
                raise ValueError(line[:120])
            row["browser"][name] = outcome
    for row in results.values():
        if set(row["browser"]) != set(FRAMEWORKS):
            raise ValueError(row)
    return results


def main():
    root = Path(sys.argv[1])
    offline = re.findall(r"^(\w+) (site(?:\.aot)?) passed$", (root/"aot.log").read_text(), re.M)
    expected = [(f, mode) for f in FRAMEWORKS[:4] for mode in ("site", "site.aot")]
    if offline != expected:
        raise ValueError("missing isolated framework check")
    pages = {}
    for version, log in [("before", "baseline.log"), ("after", "browser.log")]:
        compiled = browser(root/log)
        start = browser(root/f"{version}-start.log")
        if set(compiled) != {"jit", "aot", "shared"} or set(start) != {"start"}:
            raise ValueError("missing CRM mode")
        pages[version] = {**compiled, **start}
    print(json.dumps(dict(integration=suites(root/"runs"), offline=offline, pages=pages), indent=2))


if __name__ == "__main__":
    main()
