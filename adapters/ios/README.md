# iOS extras

    ops/editor       EDITOR: questions, checks, previews and notes after a run
    ops/workspace    WORKSPACE: pack work for an agent, and check what comes back

The installer copies them into Forge's own ops folder: EDITOR in Pythonista and
Juno, because it needs Anvil, and WORKSPACE in PythonIDE too. An op of the same
name that you already have is left alone. pip installs do not get them.

ops/workspace/kit holds the tools and the guide that every pack carries.
docs/WORKSPACES.md is the same guide.
