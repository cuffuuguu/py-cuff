"""Shared allowlist for release builds. Never package a workspace recursively."""
MODULES = """
cleanup compatibility diagnostics discovery gpu install inventory language launcher
operations project_context purge py_cuff records research runtime_upgrade shared_env
storage tui updates version workspace self_update interpreters project_sync sandbox changes layout
""".split()
WEB = "app.js art.svg index.html lab.js logo.svg style.css".split()
