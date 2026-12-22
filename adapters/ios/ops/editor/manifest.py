"""EDITOR op manifest: what Forge's registry needs to load it.

Role: contracts · Part of: anvil/editor_op
"""

MANIFEST = {
    'name': 'editor',
    'op': 'EDITOR',
    'kind': 'custom-op',
    'version': '0.3.0',
    'risk': 'local-ui',
    'summary': 'Open Pythonista editor files, jump to lines, and apply review annotations after a Forge run.',
    'domains': ['pythonista', 'editor', 'review', 'navigation'],
}