"""
Try a bundle's file operations, in order, on copies.

Role: run · Part of: forge/core/dryrun

    trial = try_operations(ctx, ops)

        trial.problems      why the bundle cannot go through, in words
        trial.results       {number: the engine's own result}
        trial.changes       net changes, as content_records.collect_changes
        trial.before        {number: {path: state it finds there}}
        trial.scripts       {number: a script as its RUN would find it}
        trial.watched       {path: live state now, before anything ran}
        trial.stuck         files that REVERT could not put back afterwards

The real engine runs the whole list on a scratch folder. Before each operation
it asks trial.step. File operations go ahead. Everything else is stood in for,
and a RUN's script is read at that moment, so an earlier edit is in it and a
later one is not.

Only what the operations name is copied, never the whole project. The live files
are only ever read. Links are not followed: a link found inside a copied folder
is made again pointing nowhere, so nothing written here can reach a real file.
"""

import os
import shutil
import tempfile

from . import imports
from .paths import (
    MOST_BYTES, MOST_FILES, TooMuch, clean_path, file_in_the_way, folder_files,
    full_name, live_path, state, target_path,
)


# ----- Editable settings ------------------------------------------------

# A longer script is named, but its code is not carried with the dry run.
MAX_SCRIPT_BYTES = 256 * 1024


# ----- Fixed vocabulary -------------------------------------------------

EDITS = ('WRITE', 'REPLACE', 'INSERT', 'DELETE')
TRANSFERS = ('COPY', 'MOVE')
TRIED = EDITS + TRANSFERS
_NOWHERE = os.path.join(os.sep, 'nonexistent', 'forge-dry-run-link')


def names_of(op):
    """The paths whose state decides what this operation does."""
    names = [target_path(op)] if op['op'] in TRIED + ('RUN',) else []
    if op['op'] in TRANSFERS:
        names.append(clean_path(op['directives'].get('TO')))
    return [name for name in names if name]


def try_operations(ctx, ops):
    from forge.core.content_records import collect_changes, release_content_store
    from forge.core.engine import execute_ops

    trial = Trial(ctx)
    try:
        for number, op in enumerate(ops, 1):
            for name in names_of(op):
                problem = trial.bring(name)
                if problem:
                    trial.problems.append('Operation %d, %s %s: %s' % (
                        number, op['op'], name, problem))
        if trial.problems:
            return trial
        results = execute_ops(ops, trial.scratch['project_root'], trial.run,
                              environment=trial.scratch['environment'],
                              step=trial.step)
        trial.results = dict(enumerate(results, 1))
        for number, result in trial.results.items():
            if result['status'] not in ('APPLIED', 'SKIPPED_AFTER_FAILURE'):
                trial.problems.append('Operation %d, %s %s: %s. %s' % (
                    number, result['op'], result['target'], result['status'],
                    str(result['message']).split('\n')[0]))
        trial.changes = collect_changes(trial.run)
        trial.stuck = [full_name(item) for item in trial.changes
                       if item.get('existed_before') and trial.no_way_back(item)]
        return trial
    finally:
        release_content_store(trial.run)
        shutil.rmtree(trial.folder, ignore_errors=True)


class Trial:

    def __init__(self, ctx):
        from forge.core.environment import from_ctx
        from forge.core.models import make_run

        self.ctx = ctx
        self.problems, self.changes, self.stuck = [], [], []
        self.results, self.before, self.scripts, self.watched = {}, {}, {}, {}
        self._known = set()              # names that were looked for and copied
        self._places = []                # (real path, root name) of each of them
        self._files = self._bytes = 0
        self.folder = os.path.realpath(tempfile.mkdtemp(prefix='forge-dryrun-'))
        environment = dict(from_ctx(ctx) or {})
        environment.update(
            project_root=os.path.join(self.folder, 'project'),
            forge_home=os.path.join(self.folder, 'home'),
            storage_root=os.path.join(self.folder, 'home', 'artifacts'),
            roots={name: os.path.join(self.folder, 'roots', name)
                   for name in environment.get('roots') or {}},
        )
        self.scratch = {'environment': environment,
                        'project_root': environment['project_root']}
        for place in [environment['project_root']] + list(environment['roots'].values()):
            os.makedirs(place)
        self.run = make_run(mode='dev', project_root=environment['project_root'])

    # ----- Copying what is needed ---------------------------------------

    def bring(self, name):
        """Make the scratch folder match the live one at name. '' or a problem."""
        if name in self._known:
            return ''
        path, problem = live_path(self.ctx, name)
        problem = problem or self._second_name(name, path) or self._cannot_write(path)
        if problem:
            return problem
        self._known.add(name)
        self.watched[name] = state(self.ctx, name)
        copy = self._copy_of(name)
        in_the_way = file_in_the_way(path)
        try:
            if in_the_way:
                # Keep it: an earlier operation may delete it or move it aside.
                up = os.path.relpath(path, in_the_way).count(os.sep) + 1
                for _ in range(up):
                    copy = os.path.dirname(copy)
                self._copy_file(in_the_way, copy)
            elif os.path.isdir(path):
                self._copy_folder(name, path, copy)
            elif os.path.isfile(path):
                self._copy_file(path, copy)
            elif os.path.lexists(path):
                return 'it is not an ordinary file or folder'
            else:
                self._copy_parents(path, copy)
        except TooMuch as error:
            return 'it is too large to try on a copy, %s' % error
        except OSError as error:
            return 'it could not be copied to try it: %s' % type(error).__name__
        return ''

    def _copy_of(self, name):
        from forge.core.file_safety import resolve_root

        root, rest, _ = resolve_root(self.scratch, name)
        return os.path.normpath(os.path.join(root, rest))

    def _second_name(self, name, path):
        """The same place under two root names would be two separate copies."""
        from forge.core.file_safety import split_root_prefix

        root = split_root_prefix(name)[0] or ''
        for other, other_root in self._places:
            if root != other_root and (
                    (path + os.sep).startswith(other + os.sep)
                    or (other + os.sep).startswith(path + os.sep)):
                return 'this bundle names the same place in two ways'
        self._places.append((path, root))
        return ''

    def _cannot_write(self, path):
        while not os.path.lexists(path):
            path = os.path.dirname(path)
        return '' if os.access(path, os.R_OK) else 'it cannot be read'

    def _copy_parents(self, path, copy):
        """The folders that exist above a missing file, so making them matters
        only where it would for real."""
        above, copy = os.path.dirname(path), os.path.dirname(copy)
        while not os.path.isdir(above):
            above, copy = os.path.dirname(above), os.path.dirname(copy)
        os.makedirs(copy, exist_ok=True)

    def _copy_file(self, path, copy):
        if os.path.lexists(copy):
            return
        self._files += 1
        self._bytes += os.path.getsize(path)
        if self._files > MOST_FILES:
            raise TooMuch('more than %d files' % MOST_FILES)
        if self._bytes > MOST_BYTES:
            raise TooMuch('more than %d MB' % (MOST_BYTES // 1024 // 1024))
        os.makedirs(os.path.dirname(copy), exist_ok=True)
        shutil.copyfile(path, copy)

    def _copy_folder(self, name, path, copy):
        os.makedirs(copy, exist_ok=True)
        for folder, folders, _ in os.walk(path):
            for each in folders:
                full = os.path.join(folder, each)
                if not os.path.islink(full):
                    os.makedirs(os.path.join(copy, os.path.relpath(full, path)),
                                exist_ok=True)
        for relative, found in folder_files(path):
            target = os.path.join(copy, *relative.split('/'))
            self._known.add(clean_path(name + '/' + relative))
            if os.path.islink(found) or not os.path.isfile(found):
                if not os.path.lexists(target):
                    os.symlink(_NOWHERE, target)
            else:
                self._copy_file(found, target)

    def no_way_back(self, change):
        """REVERT removes files, not folders. So a file cannot return where the
        bundle leaves a folder, or under a place it leaves as a file."""
        path = self._copy_of(full_name(change))
        return os.path.isdir(path) or bool(file_in_the_way(path))

    # ----- One operation at a time --------------------------------------

    def step(self, ctx, number, op):
        """What the engine asks before each operation: None to go ahead, or the
        result to use in its place."""
        names = names_of(op)
        if names:
            self.before[number] = {name: state(self.scratch, name) for name in names}
        if op['op'] == 'RUN':
            self.scripts[number] = self._script(target_path(op), op)
        return None if op['op'] in TRIED else ('APPLIED', 'Not tried')

    def look(self, name):
        """The path to read name from, as things stand at this step, or ''."""
        path = self._copy_of(name)
        if os.path.isfile(path):
            return path
        if name in self._known or os.path.lexists(path):
            return ''
        live, problem = live_path(self.ctx, name)
        return live if not problem and os.path.isfile(live) else ''

    def _script(self, name, op):
        found = self.look(name)
        row = {'path': name, 'text': None, 'why': '', 'sha': None,
               'loads': [], 'loads_all': True, 'unread': []}
        if not found:
            row['why'] = 'there is no such script when this step is reached'
            return row
        with open(found, 'rb') as handle:
            data = handle.read(MAX_SCRIPT_BYTES + 1)
        row['sha'] = state(self.scratch, name).partition(':')[2]
        if len(data) > MAX_SCRIPT_BYTES:
            row['why'] = 'it is too large to show'
            return row
        try:
            row['text'] = data.decode('utf-8')
        except UnicodeDecodeError:
            row['why'] = 'it is not text'
            return row
        if name.endswith('.py'):
            folders = [folder.strip() for folder in
                       op['directives'].get('PATHS', '').split(',') if folder.strip()]
            row.update(imports.loaded_by(name, folders, self.look))
            for each in row['loads']:
                if each not in self._known and self._copy_of(each) != self.look(each):
                    self.watched.setdefault(each, state(self.ctx, each))
        return row
