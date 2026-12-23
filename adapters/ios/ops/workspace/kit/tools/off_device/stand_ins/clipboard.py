"""Off-device stand-in for clipboard: it holds text and nothing else sees it.

Role: check · Part of: tools/off_device · Pure
"""

text = ""


def get():
    return text


def set(value):
    global text
    text = str(value)