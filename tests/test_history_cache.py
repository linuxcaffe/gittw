"""0.7.0: `gittw history` keeps what it has read of the shared commits in .git, so the next one reads only what's
new. Whatever happens to the repo, the answer is the one a fresh read gives."""
import json
import random

import pytest

from test_sync import gittw, make_stations, stations  # noqa: F401
from test_history_list import make_busy, own  # noqa: F401


def cache(st):
    return st.path / '.git' / gittw.HISTORY_CACHE


def events(st):
    return [{k: v for k, v in e.items() if k != 'date' or e['commit']} for e in gittw.history_events(st.path)]


def same_as_fresh(st):
    kept = events(st)
    f = cache(st)
    text = f.read_bytes() if f.exists() else None
    f.unlink(missing_ok=True)
    fresh = events(st)
    f.write_bytes(text) if text else f.unlink(missing_ok=True)
    assert kept == fresh
    return kept


def reads(monkeypatch):
    """The commit ranges git log is asked for."""
    seen, real = [], gittw.git
    def spy(args, **kw):
        if args[0] == 'log':
            seen.append(args[args.index('--') - 1])
        return real(args, **kw)
    monkeypatch.setattr(gittw, 'git', spy)
    return seen


def test_the_second_read_is_only_of_what_is_new(own, monkeypatch):
    events(own)
    at = json.loads(cache(own).read_text())['at']
    own.task('1', 'modify', '+later'); own.git('commit', '-qam', 'x')
    seen = reads(monkeypatch)
    assert events(own)[0]['new'].count('later')
    assert seen == [f'{at}..HEAD']
    same_as_fresh(own)


def test_it_is_private_and_never_shared(own):
    events(own)
    assert cache(own).stat().st_mode & 0o77 == 0
    assert not own.git('status', '--porcelain').strip()


@pytest.mark.parametrize('spoil', [b'', b'{"at": "', b'[]', b'{}', b'null', b'\xff\xfe',
                                   b'{"format": 1, "at": "HEAD", "files": {}, "events": [["x"]]}'])
def test_a_damaged_cache_is_read_afresh(own, spoil):
    want = events(own)
    cache(own).write_bytes(spoil)
    assert events(own) == want and json.loads(cache(own).read_text())['events']


def test_a_cache_it_cannot_write_is_no_trouble(own):
    cache(own).mkdir()
    assert len(events(own)) == 5 and own.gittw('history').returncode == 0


def test_only_shared_commits_are_kept(own):
    """A sync rebases this station's own commits: keeping those would mean reading everything again each time."""
    own.task('add', '--', 'not pushed'); own.git('commit', '-qam', 'x')
    events(own)
    assert json.loads(cache(own).read_text())['at'] == own.git('rev-parse', '@{u}').strip()


def test_rewritten_shared_history_is_read_afresh(own):
    events(own)
    own.git('reset', '-q', '--hard', 'HEAD~2'); own.task('add', '--', 'other'); own.git('commit', '-qam', 'x')
    own.git('push', '-qf')
    assert 'other' in same_as_fresh(own)[0]['new']


def test_a_merge_after_the_cache(own):
    events(own)
    own.git('checkout', '-qb', 'side'); own.task('add', '--', 'on the side'); own.git('commit', '-qam', 'x')
    own.git('checkout', '-q', 'master'); (own.path / 'note').write_text('n')
    own.git('add', 'note'); own.git('commit', '-qm', 'y')
    own.git('merge', '-q', '--no-edit', 'side'); own.git('push', '-q')
    assert 'on the side' in same_as_fresh(own)[0]['new']


def test_no_remote(own):
    own.git('remote', 'remove', 'origin')
    events(own)
    assert cache(own).exists()
    own.task('1', 'done')
    same_as_fresh(own)


@pytest.mark.parametrize('seed', [1, 2])
def test_any_sequence_of_edits_and_syncs(tmp_path, seed, monkeypatch):
    monkeypatch.setattr(gittw, 'HISTORY_KEEP_EVERY', 3)
    rnd, pair = random.Random(seed), make_busy(tmp_path)
    for i in range(16):
        st = rnd.choice(pair)
        act = rnd.choice(['add', 'mod', 'done', 'commit', 'sync', 'sync'])
        if act == 'add':    st.task('add', '--', f'n{i}')
        elif act == 'mod':  st.task('1', 'modify', f'+t{i}')
        elif act == 'done':
            left = [t['uuid'] for t in st.tasks('status:pending')]
            if len(left) > 1: st.task(rnd.choice(sorted(left)[1:]), 'done')
        elif act == 'commit': st.git('commit', '-qam', f'c{i}')
        else:               st.gittw('sync')
        same_as_fresh(rnd.choice(pair))
