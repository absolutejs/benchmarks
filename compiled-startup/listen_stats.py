"""Paired phase medians for two independently compiled AOT comparisons."""
import json
from pathlib import Path
from statistics import median
from crm_stats import median_interval
from listen_probe import ROUNDS


def summarize(data):
    rows = data['samples']
    for copy in ("1","2"):
        before,after = [[r for r in rows if r['build']==version+copy] for version in ("before","after")]
        if any([r['round'] for r in group] != list(range(ROUNDS)) for group in (before,after)):
            raise ValueError('incomplete comparison')
        for field,previous in (("load",None),("bind","load"),("listen","bind"),("listen",None),
                               ("connect","listen"),("first","connect"),("first",None)):
            def phase(row):
                return row[field]-(row[previous] if previous else 0)
            a,b = [list(map(phase,group)) for group in (before,after)]
            delta = [y-x for x,y in zip(a,b,strict=True)]
            yield copy,(previous or "start")+"-"+field,median(a),median(b),median(delta),*median_interval(delta)


if __name__ == "__main__":
    for name in ("listen", "listen-retained"):
        print(name)
        data = json.loads((Path(__file__).parent/"results"/(name+".json")).read_text())
        for copy, phase, *values in summarize(data):
            print(copy, phase, *(round(v, 3) for v in values))
