#!/usr/bin/env python3
"""Check a relocated, statically linked server using the installed Glosso std."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import integration

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", help="Also exercise install and reinstall with this compiler")
    args = parser.parse_args()
    if sys.platform != "linux":
        raise SystemExit("This relocation test currently targets Linux.")
    with tempfile.TemporaryDirectory(prefix="glolsp-standalone-") as temporary:
        relocated = Path(temporary) / "relocated bundle"
        if args.compiler:
            prefix = Path(temporary) / "install prefix"
            command = [args.compiler, "compile", "first.glo", "--cache-dir=build/cache", "--",
                       "install", "--prefix", str(prefix)]
            for attempt in range(2):
                subprocess.run(command, cwd=ROOT, check=True)
                server = prefix / "bin/glolsp"
                # libglosso is linked in; nothing is installed beside the executable.
                assert sorted(p.name for p in prefix.iterdir()) == ["bin"], list(prefix.iterdir())
                assert sorted(p.name for p in server.parent.iterdir()) == ["glolsp"]
                # Installing again must replace a read-only executable.
                if attempt == 0:
                    server.chmod(0o555)
            prefix.rename(relocated)
            server = relocated / "bin/glolsp"
        else:
            relocated.mkdir()
            server = relocated / "glolsp"
            shutil.copy2(ROOT / "build/glolsp", server)
        assert os.access(server, os.X_OK), server
        os.environ.pop("GLOSSO_STD", None)
        os.environ.pop("LD_LIBRARY_PATH", None)
        # A working directory outside the checkout catches paths resolved
        # against the build's own directory.
        working = Path(temporary) / "unrelated"
        working.mkdir()
        os.chdir(working)
        integration.SERVER = server
        client = integration.LspClient()
        try:
            client.request("initialize", {
                "processId": None, "rootUri": working.as_uri(), "capabilities": {},
                "initializationOptions": {"scanWorkspace": False},
            })
            mappings = Path(f"/proc/{client.process.pid}/maps").read_text()
            # libglosso is part of the executable: no shared library is loaded.
            assert "libglosso.so" not in mappings, mappings
        finally:
            client.stop()
        # Includes Bindgen, module arguments and overlays.
        subprocess.run([sys.executable, str(ROOT / "tests/compiler_lsp.py"),
                        "--server", str(server)], check=True)
        subprocess.run([sys.executable, str(ROOT / "tests/integration.py"),
                        str(server), "-k",
                        "test_default_configuration_reports_edits_and_uses_installed_std"],
                       check=True)
    print("standalone relocated server passed")


if __name__ == "__main__":
    main()
