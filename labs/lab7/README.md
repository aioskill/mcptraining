# Lab 7 · Deploy a multi-agent workflow

In this 20-minute lab, a campus IT assistant looks up the recorded status of an application
and asks what to do next. A coordinator calls two rule-based workers. The inventory worker
retrieves the record through MCP, and the assessment worker recommends a next step.

Run this lab after Lab 2. It uses the supplied `lab2/local_server.py` from Lab 1.
The lab runs its own sandboxed Docker Compose services from `lab7/compose.yaml`.

Open the [Lab 7 workbook section](../../LabExecises.md#lab-7--deploy-a-multi-agent-workflow)
for the architecture, startup commands, sandbox rules, and worker failure and recovery steps.
