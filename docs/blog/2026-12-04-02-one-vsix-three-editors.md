# Testing one VSIX in three editors

Keika ships the same desktop extension for VS Code, Cursor and Windsurf. To check compatibility, we installed the package in real editors and followed a workspace task from its first process event to its exit code.

## What an installation check misses

An editor can accept a VSIX and still fail to deliver the events that the monitor needs. For the Cursor and Windsurf checks, a fresh profile loaded the packaged extension and an empty workspace. A test task started Node.js, allocated 32 MiB, held the buffer for twelve seconds and exited. The test opened the monitor, waited for at least two samples and checked that the peak exceeded the allocation. Node and the rest of the process also occupy memory.

| Desktop host tested on macOS | What we observed |
|---|---|
| VS Code | Two simultaneous tasks with the same name kept distinct run IDs, peaks and exit codes. A selected run could carry a Git comparison and a JUnit report into its Markdown handoff. |
| Cursor 3.32.25 | The monitor opened for the process reported by the editor, recorded seven samples and observed exit code 0. |
| Windsurf (Devin Desktop) 3.16.16 | The same package and workload produced seven samples and exit code 0. |

Seven was the count in these runs. Scheduling varies, so the test checks for enough samples to establish an interval instead of requiring an exact count. An ordinary terminal command or a background chat job appears in the task list only if its host exposes it as a workspace task.

## Repeat the desktop check

From a Keika checkout, pass the editor’s CLI and the downloaded VSIX to the host check. Node.js must be on PATH. The check creates a temporary profile and workspace and prints the host name, API version, PID, sample count, peak bytes and exit code.

```bash
python3 tools/test_editor_host.py /path/to/editor-cli /path/to/keika.vsix
```

For everyday use, install the package with **Extensions: Install from VSIX**, start a workspace task and select its name under **Keika → Tasks**. [Installation guide](../guide/vscode.html) · [Platform support](../guide/platforms.html).
