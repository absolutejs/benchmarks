"""Diagnostic CRM compiler input experiment, not a production replacement."""
from pathlib import Path
import shutil
import sys
from instrument import replace


def split(dist, target):
    shutil.copytree(dist, target)
    compiler, = (target / "cli").glob("compile-*.js")
    replace(compiler, "splitting: aot && !buildConfig.angularDirectory && Boolean(",
            "splitting: aot && Boolean(")
    # Split outputs sit next to the entry. Preserve Angular vendor identity.
    replace(compiler, "await rewriteImports([outputPath], angularServerVendorPaths);",
            '''await rewriteImports([outputPath, ...serverBundle.outputs
                .filter(output => output.kind === "chunk")
                .map(output => output.path)], angularServerVendorPaths);''')


if __name__ == "__main__":
    split(Path(sys.argv[1]), Path(sys.argv[2]))
