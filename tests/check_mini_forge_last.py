"""Mini Forge LAST regression tests."""

import runpy
import tempfile
from pathlib import Path


source = Path(__file__).resolve().parent.parent / 'mini_forge.py'
mf = runpy.run_path(str(source))
run = mf['run_bundle']

print('MINI FORGE', mf['VERSION'])
print('Source:', source.name)
print('Lines:', len(source.read_text(encoding='utf-8').splitlines()))

with tempfile.TemporaryDirectory() as folder:
    root = Path(folder).resolve()
    last = root / mf['LAST_FILE']
    undo = root / mf['UNDO_FILE']

    def execute(bundle):
        return run(bundle, root)

    assert 'No saved packet' in execute('LAST')
    assert not last.exists()
    print('PASS  first-run recovery')

    packet = execute('MAP .')
    assert 'Status: APPLIED' in packet
    assert last.read_bytes().decode('utf-8') == packet
    assert execute('LAST') == packet
    assert execute('last') == packet
    assert execute('  LAST\n') == packet
    print('PASS  exact packet recovery')

    assert execute(packet) == packet
    assert execute(packet) == packet
    assert execute('LAST') == packet
    print('PASS  accidental clipboard reruns')

    assert 'Status: EMPTY' in execute('')
    assert 'Status: EMPTY' in execute('  \n')
    assert 'Status: EMPTY' in execute('# hello')
    assert execute('LAST') == packet
    print('PASS  empty inputs preserve recovery')

    failed = execute('READ nonexistent.py')
    assert 'Status: FAILED' in failed
    assert execute('LAST') == failed
    print('PASS  failed operation recovery')

    malformed = execute('NOT_AN_OPERATION')
    assert 'FAILED_PARSE' in malformed
    assert execute('LAST') == malformed
    print('PASS  parse failure recovery')

    write = '\n'.join([
        'WRITE demo.py',
        'BEGIN_BODY',
        'print("Hello 🔥")',
        'END_BODY',
    ])
    result = execute(write)
    assert 'Status: APPLIED' in result
    assert execute('LAST') == result
    snapshot = undo.read_bytes()

    read = execute('READ demo.py')
    assert '🔥' in read
    assert execute('LAST') == read
    assert undo.read_bytes() == snapshot
    print('PASS  Unicode and independent undo state')

    result = execute('UNDO')
    assert 'Status: APPLIED' in result
    assert not (root / 'demo.py').exists()
    assert execute('LAST') == result
    print('PASS  undo recovery')

    result = execute('UNDO')
    assert (root / 'demo.py').exists()
    assert execute('LAST') == result
    print('PASS  redo recovery')

    for filename in (mf['LAST_FILE'], mf['UNDO_FILE']):
        result = execute('DELETE ' + filename)
        assert 'Protected file' in result
        assert (root / filename).exists()
    print('PASS  internal file protection')

    result = execute('LAST\n\nDELETE demo.py')
    assert 'FAILED_PARSE' in result
    assert (root / 'demo.py').exists()
    print('PASS  standalone command gating')

    packet = execute('READ demo.py')
    fresh = runpy.run_path(str(source))
    assert fresh['run_bundle']('LAST', root) == packet
    print('PASS  fresh harness recovery')

    result = execute('BOOT')
    assert 'OPERATIONS (12)' in result
    assert '1.0.0-rc5' in result
    assert '- LAST' in result
    print('PASS  updated boot manual')

print('ALL LAST TESTS PASSED')
