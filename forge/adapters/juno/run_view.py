"""Anvil over Juno, for a launcher from before forge/adapters/over_app.py.

Role: present · Part of: forge/adapters/juno
"""
from forge.adapters import over_app


def show(run, documents, forge_home):
    return over_app.show(run, documents, forge_home, app='juno')
