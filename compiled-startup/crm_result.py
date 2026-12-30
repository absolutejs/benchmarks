"""Record the fixed-build CRM checks. Never include raw server output."""
import json
from pathlib import Path
import sys

from crm_launch import describe, MODES
from matrix_report import browser, FRAMEWORKS
from run import digest


def check_modes(compiled, start):
    if set(compiled) != set(MODES) or set(start) != {"start"}:
        raise ValueError("missing CRM mode")
    pages = {**start, **compiled}
    for mode, row in pages.items():
        if row["browser"] != dict.fromkeys(FRAMEWORKS, "passed"):
            raise ValueError(f"failed CRM workflow in {mode}")
        if row["invalid_fetch"] or row["server_exit"]:
            raise ValueError(f"SSR error in {mode}")
    return pages


def main():
    root = Path(sys.argv[1]).resolve()
    pages = check_modes(browser(root/"browser.log"), browser(root/"start.log"))
    build = describe(root/"after")
    print(json.dumps(dict(pages=pages, build=build, package_sha256=digest(Path(sys.argv[2]))), indent=2))


if __name__ == "__main__":
    main()
