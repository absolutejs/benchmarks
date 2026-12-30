"""Compare error responses on the built API hook benchmark servers."""
import http.client
import os
from pathlib import Path
import sys

from crm_load import server


def missing(root, name):
    with server(root, name) as (_, port):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            errors = []
            for headers in ({"Accept": "application/json"}, {"Accept": "text/html"},
                            {"HX-Request": "true"}):
                conn.request("GET", "/api/absent-for-hook-test", headers=headers)
                response = conn.getresponse()
                errors.append((response.status, response.getheader("Content-Type"), response.read()))
            return errors
        finally:
            conn.close()


if __name__ == "__main__":
    root = Path(sys.argv[1]).resolve()
    os.environ["CRM_PROBE_PLUGIN"] = "on"
    for case in ("absolute", "crm"):
        for mode in ("jit", "aot"):
            name = case+"-"+mode
            before, after = [missing(root/rev, name) for rev in ("old", "new")]
            print(name, [(status, kind, len(body)) for status, kind, body in after])
            if before != after or any(status != 404 for status, _, _ in after):
                raise ValueError("changed or unexpected missing route response")
