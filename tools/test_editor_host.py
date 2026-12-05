"""Install a VSIX in an isolated desktop profile and run a real workspace task."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("editor", help="editor CLI executable or full path")
    parser.add_argument("vsix", type=Path, help="packaged Keika extension")
    args = parser.parse_args()
    node = shutil.which("node")
    editor = shutil.which(args.editor)
    if not (node and editor and args.vsix.is_file()):
        parser.error("an editor CLI, Node.js and an existing VSIX are required")

    with tempfile.TemporaryDirectory(prefix="keika-host-") as temp:
        root = Path(temp)
        smoke, workspace = root / "smoke", root / "workspace"
        smoke.mkdir()
        workspace.mkdir()
        manifest = {"name": "keika-host-check", "publisher": "local-test", "version": "0.0.1",
                    "engines": {"vscode": "^1.95.0"}, "main": "./main.cjs"}
        (smoke / "package.json").write_text(json.dumps(manifest))
        (smoke / "main.cjs").write_text("exports.activate = () => {};")
        shutil.copy(Path(__file__).resolve().parents[1] / "editors/vscode/test/hostSmoke.cjs", smoke)
        result = smoke / "result.json"
        cli = [editor, "--user-data-dir", str(root / "profile"), "--extensions-dir", str(root / "extensions")]
        subprocess.run([*cli, "--install-extension", str(args.vsix.resolve())], check=True, timeout=120)
        command = [*cli, "--disable-workspace-trust", "--skip-welcome", "--disable-updates",
                   "--extensionDevelopmentPath=" + str(smoke), "--extensionTestsPath=" + str(smoke / "hostSmoke.cjs"),
                   str(workspace)]
        with subprocess.Popen(command, env={**os.environ, "KEIKA_TEST_NODE": node}) as proc:
            try:
                deadline = time.monotonic() + 120
                while not result.exists():
                    if proc.poll() not in (None, 0):
                        raise RuntimeError(f"editor exited with code {proc.returncode}")
                    if time.monotonic() >= deadline:
                        raise TimeoutError("editor did not produce a task result")
                    time.sleep(0.25)
                data = json.loads(result.read_text())
                if "error" in data:
                    raise RuntimeError(data["error"])
                print(json.dumps(data))
            finally:
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.terminate()


if __name__ == "__main__":
    main()
