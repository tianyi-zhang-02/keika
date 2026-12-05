# How much memory did this task use?

Two tasks named *Validate reports* ran at the same time. One exited successfully with a sampled peak of 61.9 MiB. The other exited with code 3 and reached 110.5 MiB. Keeping those results apart starts with the editor’s task events.

## Follow one execution

The editor gives Keika a separate execution object for each launch. Keika assigns it a run ID and attaches the process ID when the host reports one. The task name is just the label you click. On each sample the extension walks from the reported process to its descendants. It checks the root process’s start time so that a recycled PID cannot silently take over a run.

Open **Keika → Tasks** and select a running workspace task. If Keika saw the task after it had already started, it may have a name without the original PID. In that case there is no process tree to measure.

## Read a sample

| Reading | What the number measures |
|---|---|
| CPU | Change in process CPU time between samples, divided by elapsed time. One fully occupied core is 100%. The first observation has no earlier value to compare. |
| RSS | Resident memory summed across the observed process tree. Shared pages can appear in more than one process’s total. |
| Peak sampled RSS | The largest observed sum for this run. A short-lived child or a spike between samples can escape observation. |

The extension samples active tasks while the monitor is visible and schedules the next poll about two seconds after each poll finishes. The finished view records the sample count and observation window. In the successful run above, eight samples covered about twelve seconds of a 14.4-second task. That window matters when comparing peaks across runs.

## Read local model memory separately

Keika asks Ollama on the workspace host which models are loaded. The panel shows the model name, loaded size and reported VRAM. Two tasks can share a model server. Seeing a model alongside the selected task establishes that it was loaded on that host. Assigning its VRAM to a particular request would require evidence the inventory does not supply.

Save the Markdown handoff before closing the editor window if you want to keep the run ID, exit code and sampled peak. [Task monitor and handoff guide](../guide/vscode.html).
