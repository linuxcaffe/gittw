"""`gittw claim`: take a shared task, unless it's someone else's. Never touches ~/.task."""
import argparse

import pytest

from test_group_sync import gittw, pytestmark, remote, tick, two  # noqa: F401


def test_claim_takes_and_starts_it(two):
    djp, sam = two
    sam.sync()
    sam.mod('shared', 'modify', '+review')
    out = sam.gittw('claim', sam.get('shared')['uuid'][:8]).stdout
    assert 'Claimed' in out and 'started it' in out and out.count('Sync complete.') == 2
    djp.sync()
    t = djp.get('shared')
    assert (t['user'], t['state']) == ('sam', 'started') and t['start'] and 'review' not in t.get('tags', [])
    assert 'already yours, and started' in sam.gittw('claim', t['uuid']).stdout


def test_someone_elses_is_refused(two):
    djp, sam = two
    djp.mod('shared', 'modify', 'user:djp')
    djp.sync()
    r = sam.gittw('claim', djp.get('shared')['uuid'], ok=False)    # its sync first brings djp's claim
    assert r.returncode and "is djp's" in r.stderr and 'modify user:' in r.stderr
    t = sam.get('shared')
    assert t['user'] == 'djp' and 'start' not in t and 'state' not in t


def test_no_start_and_back_from_review(two):
    djp, sam = two
    sam.sync()
    sam.mod('shared', 'modify', 'state:review')
    out = sam.gittw('claim', sam.get('shared')['uuid'], '--no-start', '--no-sync').stdout
    assert 'Claimed' in out and 'started' not in out and 'Sync' not in out
    t = sam.get('shared')
    assert t['user'] == 'sam' and 'start' not in t and 'state' not in t


def test_refused_without_a_name_or_for_a_private_task(two):
    djp, sam = two
    r = djp.gittw('claim', djp.get('private thing')['uuid'], '--no-sync', ok=False)
    assert r.returncode and "isn't shared" in r.stderr
    (sam.path / 'local.rc').write_text('gittw.device = attic\ngittw.clock_check = no\n')
    r = sam.gittw('claim', '1', ok=False)
    assert r.returncode and 'gittw.user' in r.stderr


def test_two_claim_at_once_and_the_later_one_is_told(two, monkeypatch):
    djp, sam = two
    sam.sync()
    uuid = sam.get('shared')['uuid']
    for k in ('TASKRC', 'HOME', 'TW_TASK_DIR', 'GIT_CONFIG_GLOBAL', 'GIT_CONFIG_NOSYSTEM'):
        monkeypatch.setenv(k, sam.env[k])
    sync, calls = gittw.cmd_sync, []
    def meanwhile(args):
        calls.append(1)
        if len(calls) == 2:                           # sam has claimed it here; djp claims it too, later
            tick()
            djp.gittw('claim', uuid, '--no-sync')
            djp.sync()
        return sync(args)
    monkeypatch.setattr(gittw, 'cmd_sync', meanwhile)
    with pytest.raises(SystemExit) as e:
        gittw.cmd_claim(argparse.Namespace(task=uuid[:8], no_start=False, no_sync=False))
    assert "it's not yours" in str(e.value) and 'djp' in str(e.value)
    assert sam.get('shared')['user'] == 'djp'
