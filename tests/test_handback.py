"""`gittw handback`: a shared task goes back to whoever added it, for review. Never touches ~/.task."""
from test_group_sync import pytestmark, remote, tick, two  # noqa: F401


def test_back_to_whoever_added_it(two):
    djp, sam = two
    sam.sync()
    sam.mod('shared', 'modify', 'user:sam', '+review')
    sam.mod('shared', 'start')
    tick()
    out = sam.gittw('handback', sam.get('shared')['uuid'][:8], 'Fixed in abc1234').stdout
    assert 'back to djp for review' in out and 'Sync complete.' in out
    djp.sync()
    t = djp.get('shared')
    assert (t['user'], t['state'], t['status']) == ('djp', 'review', 'pending')
    assert 'start' not in t and 'review' not in t.get('tags', [])         # the old tag goes
    assert [a['description'] for a in t['annotations']] == ['Fixed in abc1234']
    assert 'shared' in djp.task('review')


def test_to_someone_else_and_no_sync(two):
    djp, sam = two
    sam.sync()
    uuid = sam.get('shared')['uuid']
    out = sam.gittw('handback', uuid, '--to', 'kim', '--no-sync').stdout
    assert 'back to kim' in out and 'Sync' not in out
    t = sam.get('shared')
    assert (t['user'], t['state']) == ('kim', 'review') and 'annotations' not in t


def test_refused(two):
    djp, sam = two
    sam.sync()
    refused = lambda st, *args: st.gittw('handback', *args, ok=False)
    r = refused(djp, djp.get('shared')['uuid'])
    assert r.returncode and 'you added' in r.stderr and '--to' in r.stderr
    r = refused(djp, djp.get('private thing')['uuid'], '--to', 'sam')
    assert r.returncode and "isn't shared" in r.stderr
    r = refused(sam, 'abcdef12')
    assert r.returncode and 'no task' in r.stderr
    r = refused(sam, sam.get('shared')['uuid'], '--to', 'two words:x')
    assert r.returncode and "can't be a user's name" in r.stderr
    sam.mod('shared', 'done')
    r = refused(sam, sam.get('shared')['uuid'])
    assert r.returncode and 'is completed' in r.stderr
    assert djp.get('shared').get('user') is None                          # nothing was changed


def test_state_travels(two):
    djp, sam = two
    sam.sync()
    djp.mod('shared', 'modify', 'state:todo')
    djp.sync(), sam.sync()
    assert sam.get('shared')['state'] == 'todo'
