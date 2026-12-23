"""
The top of a bundle: does it ask for a dry run, and does it say so honestly?

Role: clean · Part of: forge/core/dryrun
"""

import hashlib
import re


# ----- Fixed vocabulary -------------------------------------------------

DRYRUN = 'DRYRUN'                  # the word, the row's op and the run's status

_MARKER = re.compile(r'^dry[ _-]?run$', re.IGNORECASE)

HOW_TO = (
    'A dry run needs the word DRYRUN alone on the top line, or on the line '
    'under ENV:. Nothing ran.'
)
SEND_AGAIN = 'correct the bundle and send all of it again, with DRYRUN on top'


# ----- Reading it -------------------------------------------------------

def _top_lines(text):
    from forge.core.parser import bundle_lines

    lines = bundle_lines(text)
    while lines and not lines[0].strip():
        lines.pop(0)
    return lines


def take_marker(text):
    """Return (text without the marker line, True or False)."""
    lines = _top_lines(text)
    if lines and _MARKER.match(lines[0].strip()):
        return '\n'.join(lines[1:]), True
    return text, False


def refuse_disguise(text, bundle_app):
    """Raise when a bundle that would really run says DRYRUN near its top.

    Someone glancing at the top must never be misled. The ENV: value, the
    first operation's line and its directives may not contain the word.
    """
    letters = re.sub(r'[^a-z]', '', str(bundle_app or '').lower())
    said = 'dryrun' in letters
    for line in _top_lines(text):
        if said or not line.strip() or line.startswith('BEGIN_'):
            break
        said = re.search(r'\bDRYRUN\b', line) is not None
    if said:
        raise ValueError(HOW_TO)


def starts_dry(bundle_text):
    """True when a submitted bundle's top asks for a dry run, however wrapped."""
    from forge.core.preparse import take_env_header, unwrap_fenced_bundle

    text, _ = take_env_header(bundle_text)
    fenced = unwrap_fenced_bundle(text)
    if fenced is not None:
        text, _ = take_env_header(fenced[0])
    return take_marker(text)[1]


def fingerprint(text):
    """sha256 of the operations, whatever the line endings or blank edges."""
    from forge.core.parser import bundle_lines

    plain = '\n'.join(bundle_lines(text)).strip('\n').rstrip()
    return hashlib.sha256(plain.encode('utf-8')).hexdigest()
