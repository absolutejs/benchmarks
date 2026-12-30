"""Experimental verifier variant. Keep every check and vary only hash input reads."""
from pathlib import Path
import shutil
import sys
from instrument import replace


def buffered(source, target):
    shutil.copytree(source, target)
    chunk, = [p for p in (target/"cli").glob("index-*.js")
              if "var digest = async (path)" in p.read_text()]
    replace(chunk, 'var digest = async (path) => {', '''import {openSync,readSync,closeSync} from "node:fs";
var digest = async (path) => {''')
    replace(chunk, '''for await (const block of createReadStream(path))
    hash.update(block);''', '''const buffer = Buffer.allocUnsafe(1024*1024);
  const fd = openSync(path, "r");
  try {
    for (;;) {
      const n = readSync(fd, buffer, 0, buffer.length, null);
      if (!n) break;
      hash.update(buffer.subarray(0, n));
    }
  } finally { closeSync(fd); }''')


if __name__ == "__main__":
    buffered(Path(sys.argv[1]), Path(sys.argv[2]))
