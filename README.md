# MCP training

This repository contains the editable [lab exercise workbook](LabExecises.md),
the [lab overview and source files](labs/README.md), and the [course quiz](quiz.md).
Start with the lab overview, then follow the workbook from the `labs/` directory.

On an Ubuntu 24.04 x86-64 workstation or VM, run the one-shot setup script:

```bash
bash labs/install.sh
cd labs
source .venv/bin/activate
```

Each lab explains its own commands and expected results. The setup script installs
the Python dependencies and prepares the tools and container images used by the
exercises. Labs 1–5 use the synthetic application inventory. Lab 6 uses a separate
MySQL fixture, and Lab 7 deploys two rule-based workers.

The lab creates its virtual environment, local state, learner `participant.py`
files, and optional `labs/.env` on each student's machine. These local files are
excluded from Git. Lab 6's OpenAI exercise needs each student to provide an API
key; its Claude Code exercise uses the student's Claude Code sign-in.
