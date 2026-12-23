"""Off-device stand-in for Pythonista's console. Records what it was asked.

Role: check · Part of: tools/off_device · Pure
"""

log = []


def _record(name):
    return lambda *args, **options: log.append((name,) + args)


hud_alert, open_in, quicklook, clear, set_color, set_font = map(_record, (
    "hud_alert", "open_in", "quicklook", "clear", "set_color", "set_font"))