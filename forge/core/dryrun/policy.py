"""
Which places and effects deserve a second look, and why.

Role: settings, clean · Part of: forge/core/dryrun

This says what is true of any Forge. What one assignment may do is decided by
the operation that keeps assignments, through describe_dry_run.
"""

import os
import re

from .paths import live_path


# ----- Editable settings ------------------------------------------------

# What each kind of effect is called, and whether to point it out.
EFFECT_WORDS = {
    'read': ('Looks only', False),
    'forge_state': ('Updates Forge or project records', False),
    'external': ('Sends or fetches something outside this device', True),
    'execute': ('Runs code', True),
    'workspace': ('Changes files that a dry run cannot show', True),
    'unknown': ('Does not say what it does', True),
}

# Effects that change no project file. Anything else is not shown in full.
QUIET_EFFECTS = ('read', 'forge_state')

# Reading a path with one of these in it copies something private into the
# packet, so it is pointed out.
PRIVATE_WORDS = ('secret', 'token', 'credential', 'password', 'api_key', 'journal')


# ----- Fixed vocabulary -------------------------------------------------

# Characters that make text read differently from how it runs: ones that
# reorder a line, and ones that cannot be seen.
MISLEADING = re.compile('[\u202a-\u202e\u2066-\u2069\u200b\u200e\u200f\u2060]')


# ----- Judging a place --------------------------------------------------

def protection(ctx, path):
    """Return (kind, why a change here matters more than its size), or ('', '').

    Kinds: other_root, forge_records, installed, hidden, startup, installer,
    top_level, own_forge.
    """
    from forge.core.environment import from_ctx
    from forge.core.file_safety import split_root_prefix

    environment = from_ctx(ctx) or {}
    root, relative = split_root_prefix(path.casefold())
    parts = relative.split('/')
    if _is_under(ctx, path, environment.get('forge_home')):
        return 'forge_records', ("in Forge's own folder: its settings, run history, "
                                 'assignments and dry runs')
    if any(part.startswith('site-packages') for part in parts):
        return 'installed', 'an installed package, live after a restart'
    if root:
        return 'other_root', 'outside the project folder, in ' + root
    if any(part.startswith('.') for part in parts):
        return 'hidden', 'a hidden settings folder'
    if parts[-1].endswith('.py') and 'startup' in parts[-1]:
        return 'startup', 'may run by itself when the app starts'
    if parts[-1].endswith('.py') and 'install' in parts[-1]:
        return 'installer', 'an installer'
    if len(parts) == 1:
        return 'top_level', 'a top-level file, such as a launcher or the boot text'
    ops_root = os.path.relpath(
        os.path.realpath(environment.get('ops_root') or os.sep),
        os.path.realpath(environment['project_root'])).replace(os.sep, '/')
    first = ops_root.split('/')[0].casefold()
    if first not in ('..', '.') and parts[0] == first:
        return 'own_forge', 'part of your own Forge, loaded by the next bundle'
    return '', ''


def _is_under(ctx, path, folder):
    if not folder:
        return False
    live, problem = live_path(ctx, path)
    folder = os.path.realpath(folder)
    return not problem and (live == folder or live.startswith(folder + os.sep))


def looks_private(places):
    text = ' '.join(places).casefold()
    return any(word in text for word in PRIVATE_WORDS)


def adds_misleading(before, after):
    return len(MISLEADING.findall(after or '')) > len(MISLEADING.findall(before or ''))
