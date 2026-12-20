"""0.6.0: `gittw history` with nothing (recent changes), or a Taskwarrior filter. Real stations from
test_sync's fixture; never touches ~/.task."""
import hashlib
import json

import pytest

from test_sync import gittw, make_stations, stations  # noqa: F401
from test_who import name


def listed(st, *args):
    return json.loads(st.gittw('history', '--json', *args).stdout)['changes']


def said(st, *args):
    return [(e['description'], c) for e in listed(st, *args) for c in e['changes']]


def make_busy(path):
    a, b = make_stations(path)
    name(a, 'djp'); name(b, 'sam')
    a.task('add', 'project:home', '+roof', '--', 'gutter'); a.gittw('sync')
    b.gittw('sync'); b.task('add', 'project:home', '--', 'shingles'); b.gittw('sync')
    b.task('2', 'modify', 'priority:H'); b.gittw('sync')
    a.gittw('sync'); a.task('3', 'done'); a.gittw('sync')
    return a, b


@pytest.fixture(scope='module')
def busy(tmp_path_factory):
    """Shared: for tests that only read."""
    return make_busy(tmp_path_factory.mktemp('busy'))


@pytest.fixture(scope='module')
def unswept(tmp_path_factory):
    """Shared too, with a finished task still in pending.data, which gc would move."""
    a, b = make_busy(tmp_path_factory.mktemp('unswept'))
    a.task('1', 'done')
    return a


@pytest.fixture
def own(tmp_path):
    """For a test that changes something."""
    return make_busy(tmp_path)[0]


ALL = [('seed task', 'added'), ('gutter', 'added'), ('shingles', 'added'), ('gutter', 'priority H'),
       ('shingles', 'completed')]


def test_nothing_lists_recent_changes_newest_last(busy):
    a, _ = busy
    assert said(a) == ALL
    assert [(e['user'], e['station']) for e in listed(a)] == [('', ''), ('djp', 'a'), ('sam', 'b'), ('sam', 'b'), ('djp', 'a')]
    out = a.gittw('history').stdout.splitlines()
    assert len(out) == 5 and 'sam on b' in out[3] and 'gutter' in out[3] and 'priority H' in out[3]
    assert listed(a)[1]['uuid'][:8] in out[1]


@pytest.mark.parametrize('args, want', [
    (['-n', '2'], ALL[-2:]), (['-n2'], ALL[-2:]), (['-n', '1', 'project:home'], ALL[-1:]),
    (['project:home'], ALL[1:]), (['+roof'], [ALL[1], ALL[3]]), (['-roof'], [ALL[0], ALL[2], ALL[4]]),
    (['1', '2'], [ALL[0], ALL[1], ALL[3]]), (['(', '+roof', 'or', 'seed', ')'], [ALL[0], ALL[1], ALL[3]]),
    (['status:completed'], [ALL[2], ALL[4]]), (['gutter'], [ALL[1], ALL[3]]),
    (['--by', 'sam'], [ALL[2], ALL[3]]), (['--by=SAM', '+roof'], [ALL[3]]), (['--by', 'a'], [ALL[1], ALL[4]])])
def test_filters_options_and_who(busy, args, want):
    assert said(busy[0], *args) == want


def test_one_task_can_be_narrowed_too(busy):
    a, _ = busy
    h = json.loads(a.gittw('history', '2', '--by', 'sam', '--json').stdout)
    assert h['description'] == 'gutter' and [e['changes'] for e in h['changes']] == [['priority H']]
    assert len(json.loads(a.gittw('history', '2', '-n', '1', '--json').stdout)['changes']) == 1


@pytest.mark.parametrize('words', [['2', 'delete'], ['delete', '2'], ['2', 'done'], ['2', 'modify', '+zap'], ['add', 'x'],
                                   ['undo'], ['rc.gc=on', '2'], ['2', 'rc.data.location=/nonexistent']])
def test_a_command_among_the_words_never_runs(unswept, words):
    a = unswept
    digest = lambda: [hashlib.sha256((a.path / f).read_bytes()).hexdigest() for f in gittw.DATA_FILES]
    before = digest()
    a.gittw('history', *words, ok=False)
    assert digest() == before


def test_the_active_context_does_not_hide_anything(own):
    a = own
    a.task('context', 'define', 'roof', '+roof'); a.task('context', 'roof')
    assert said(a, 'project:home') == ALL[1:]


def test_no_match_and_a_bad_filter_say_so(busy):
    a, _ = busy
    for words, why in ((['zzz'], 'no task'), (['due:garbage('], 'parenthes'), (['--by', 'nobody'], 'no changes')):
        r = a.gittw('history', *words, ok=False)
        assert r.returncode == 1 and why in r.stderr and 'Traceback' not in r.stderr


def test_the_list_shows_what_is_not_committed_yet(own):
    a = own
    a.task('1', 'modify', '+now')
    assert listed(a)[-1]['changes'] == ['+now'] and listed(a)[-1]['commit'] == ''


def test_dropping_a_second_copy_is_not_a_removal(stations):
    """A task briefly in both files (older gittw, an adopted repo), then only in one: it was never gone."""
    a, _ = stations
    [l] = gittw._read_lines(a.path / 'pending.data')
    done = gittw.write_task(dict(gittw.parse_task(l), status='completed', end='1900000000', modified='1900000000'))
    (a.path / 'completed.data').write_text(done + '\n')
    a.git('add', '-A'); a.git('commit', '-qm', 'both')
    (a.path / 'pending.data').write_text('')
    a.git('commit', '-qam', 'one')
    uuid = gittw.parse_task(l)['uuid']
    assert [e['changes'] for e in json.loads(a.gittw('history', uuid, '--json').stdout)['changes']] == \
        [['added "seed task"'], ['completed']]


def test_dropping_a_duplicate_line_in_one_file_is_not_a_removal(stations):
    """Old repos hold the same task twice in one file; cleaning that up was shown as removed, then added."""
    a, _ = stations
    f = a.path / 'pending.data'
    [l] = gittw._read_lines(f)
    newer = gittw.write_task(dict(gittw.parse_task(l), project='p', modified='1900000000'))
    for text in (f'{l}\n{newer}\n', f'{newer}\n'):
        f.write_text(text)
        a.git('commit', '-qam', 'x')
    assert said(a) == [('seed task', 'added'), ('seed task', 'project p')]


@pytest.mark.parametrize('n, folds', [(3, False), (5, True)])
def test_a_purge_is_one_line(own, n, folds):
    """0.7.0: purging hundreds of tasks buried everything else in the list."""
    a = own
    for i in range(n):
        a.task('add', '--', f'junk{i}')
    junk = [t['uuid'] for t in a.tasks('description.has:junk')]
    a.git('commit', '-qam', 'x')
    a.task('rc.bulk=0', *junk, 'delete')
    a.gittw('sync')                     # gc: task purges only what's in completed.data
    a.task('rc.bulk=0', 'status:deleted', 'purge')
    for commit in (False, True):                                   # before it's committed, and after
        if commit:
            a.git('commit', '-qam', 'purge')
        gone = [e for e in listed(a, '-n', '100') if e['changes'] == ['removed from the data files']]
        if folds:
            [e] = gone
            assert (e['description'], e['uuid'], e['tasks']) == (f'{n} tasks', '', n) and bool(e['commit']) == commit
            [last] = listed(a, '-n', '1')
            assert last == dict(e, date=last['date']), 'one line counts as one'
            assert listed(a, '-n', '2')[0]['changes'] == ['deleted']
            assert f'{n} tasks' in a.gittw('history').stdout.splitlines()[-1]
        else:
            assert sorted(e['uuid'] for e in gone) == sorted(junk) and 'tasks' not in gone[0]
    one = json.loads(a.gittw('history', junk[0], '--json').stdout)['changes']
    assert one[-1]['changes'] == ['removed from the data files'], 'a task\'s own history still says so'
