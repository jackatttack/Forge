# Juno adapter

Runs Portable Forge in Juno (Jupyter for iOS) from the clipboard.

    forge_entry.py      clipboard bridge; Forge works in Juno's Documents
    juno_clipboard.py   UIPasteboard through ctypes (Juno has no clipboard module)

Install or update with the Juno bootstrap (bootstrap/juno.py). It installs
the runtime into Documents/site-packages, Forge home into Documents/.forge,
and these two files into Documents.

Run forge_entry.py with a bundle on the clipboard, by hand or from a
Shortcut. The packet comes back on the clipboard, and App: juno shows in
every packet.

The bootstrap also adds the EDITOR and WORKSPACE operations, and editorkit. A
pack from WORKSPACE is saved in Documents, beside your notebooks.

If Anvil does not open, the console says why and which folder it looked in. A
Shortcut that still runs a launcher from an old folder is the usual reason.

With editorkit installed, a finished run opens in Anvil, in a window over
Juno (forge/adapters/over_app.py). The script waits until you close it.
Confirm run and Run clipboard close it and go straight on to the next bundle.
Set SHOW_ANVIL = False in forge_entry.py to turn that off, or "presenter":
"builtin" in .forge/forge.json.
