"""0.5.0: who (gittw.user, the User: trailer), `gittw history`, and the clock warning. Two real stations
(test_sync's fixture) whose remote is a local path, so nothing here reaches the network."""
import json
import subprocess
import sys
import time
from datetime import datetime, timezone

import pytest

from test_sync import ROOT, U1, gittw, line, run, stations  # noqa: F401

HOOK = ROOT / 'on-exit_gittw.py'


def name(st, user):
    (st.path / 'local.rc').write_text(f'gittw.device = {st.name}\ngittw.user = {user}\n')


def history(st, *args):
    return json.loads(st.gittw('history', *args, '--json').stdout)


def changes(st, *args):
    return [c for e in history(st, *args)['changes'] for c in e['changes']]


# ── who ───────────────────────────────────────────────────────────────────────

def test_commits_carry_the_user_beside_the_station(stations):
    a, _ = stations
    name(a, 'Sam Smith')
    a.task('add', '--', 'x'); a.gittw('sync')
    out = a.git('log', '--format=%(trailers:key=User,valueonly)|%(trailers:key=Station,valueonly)', '-1')
    assert out.split() == ['Sam', 'Smith', '|a']
    assert gittw._rc_value(a.path / '.stations' / 'a', 'user') == 'Sam Smith'
    assert json.loads(a.gittw('status', '--json').stdout)['user'] == 'Sam Smith'


def test_without_a_user_nothing_is_added(stations):
    a, _ = stations
    a.task('add', '--', 'x'); a.gittw('sync')
    assert 'User:' not in a.git('log', '--format=%B')
    assert 'user' not in (a.path / '.stations' / 'a').read_text()
    assert json.loads(a.gittw('status', '--json').stdout)['user'] == ''


@pytest.mark.parametrize('where, want', [('local.rc', 'sam'), ('config/gittw.rc', 'sam'), (None, None)])
def test_the_hook_names_the_user_too(stations, where, want):
    a, _ = stations
    if where:
        (a.path / where).parent.mkdir(exist_ok=True)
        with open(a.path / where, 'a') as f:
            f.write('gittw.user = sam  # me\n')
    a.task('1', 'modify', '+x')
    subprocess.run([sys.executable, str(HOOK)], input='{"description":"seed task"}\n', text=True, env=a.env)
    body = a.git('log', '-1', '--format=%B').strip()
    assert body.startswith('task: seed task') and 'Station: a' in body
    assert ('User: sam' in body) if want else ('User:' not in body)


def test_log_says_who_and_where(stations):
    a, b = stations
    name(a, 'sam')
    a.task('add', '--', 'x'); a.gittw('sync')
    b.task('add', '--', 'y'); b.gittw('sync')
    out = b.gittw('log').stdout
    assert '(sam on a)' in out and '(b)' in out and 'seed' in out


# ── history ───────────────────────────────────────────────────────────────────

def test_history_tells_each_change_and_who_made_it(stations):
    a, b = stations
    name(a, 'djp'); name(b, 'sam')
    u = a.tasks()[0]['uuid']
    a.task('1', 'modify', 'due:2030-01-02', '+roof', 'project:home'); a.gittw('sync')
    b.gittw('sync'); b.task('1', 'annotate', 'call [Bob] "now"'); b.gittw('sync')
    b.task('1', 'start'); b.gittw('sync')
    b.task('1', 'modify', 'due:', '-roof', '--', 'renamed'); b.gittw('sync')
    a.gittw('sync'); a.task('1', 'done'); a.gittw('sync'); b.gittw('sync')
    h = history(b, u)
    assert h['uuid'] == u and h['description'] == 'renamed'
    got = [(e['user'], e['station'], e['changes']) for e in h['changes']]
    assert got[0] == ('', '', ['added "seed task"'])
    assert got[1][:2] == ('djp', 'a')
    assert set(got[1][2]) == {'due 2030-01-02', 'project home', '+roof'}
    assert got[2] == ('sam', 'b', ['annotated "call [Bob] "now""'])
    assert got[3] == ('sam', 'b', ['started'])
    assert got[4][:2] == ('sam', 'b')
    assert set(got[4][2]) == {'due removed (was 2030-01-02)', '-roof', 'description "seed task" → "renamed"'}
    assert got[5] == ('djp', 'a', ['completed'])
    assert len(got) == 6, 'gc moving it to completed.data is not a change'
    text = b.gittw('history', u).stdout
    assert 'sam on b' in text and 'renamed' in text.splitlines()[0]


def test_history_takes_an_id_or_the_start_of_a_uuid(stations):
    a, _ = stations
    u = a.tasks()[0]['uuid']
    assert history(a, '1')['uuid'] == history(a, u[:8])['uuid'] == history(a, u)['uuid'] == u


@pytest.mark.parametrize('what', ['99', 'deadbeef', 'nonsense', '../x', '1.*', '--foo'])
def test_history_of_nothing_says_so(stations, what):
    r = stations[0].gittw('history', '--', what, ok=False)
    assert r.returncode == 1 and ('no task' in r.stderr or "can't use that filter" in r.stderr) and 'Traceback' not in r.stderr


def test_history_follows_undeletes_and_dependencies(stations):
    a, _ = stations
    a.task('add', '--', 'other'); a.gittw('sync')
    one, two = [t['uuid'] for t in sorted(a.tasks(), key=lambda t: t['id'])]
    a.task('1', 'modify', f'depends:{two}'); a.gittw('sync')
    a.task(two, 'delete'); a.gittw('sync')
    a.task(two, 'modify', 'status:pending'); a.gittw('sync')
    assert f'+depends {two[:8]}' in changes(a, one)
    assert changes(a, two) == ['added "other"', 'deleted', 'reopened'], 'the task depending on it is not its history'


def test_history_shows_what_is_not_committed_yet(stations):
    a, _ = stations
    a.task('1', 'modify', '+now')
    last = history(a, '1')['changes'][-1]
    assert last['changes'] == ['+now'] and last['commit'] == ''
    assert 'not committed yet' in a.gittw('history', '1').stdout


def test_changes_between_two_lines():
    old = line(U1, 'one', 1, priority='L', wait='1900000000')
    new = line(U1, 'one', 2, priority='H', wait='1900086400', annotation_5='n')
    d = lambda t: datetime.fromtimestamp(t).strftime('%Y-%m-%d %H:%M').replace(' 00:00', '')
    assert gittw.task_changes(old, new) == ['annotated "n"', 'priority L → H', f'wait {d(1900000000)} → {d(1900086400)}']
    assert gittw.task_changes(old, old) == []
    assert gittw.task_changes(old, None) == ['removed from the data files']
    assert gittw.task_changes(old, '[broken') == ['changed (a line gittw can\'t read)']


# ── the clock ─────────────────────────────────────────────────────────────────

@pytest.mark.parametrize('url, host', [
    ('git@codeberg.org:me/tasks.git', 'codeberg.org'), ('ssh://git@git.example.org:2222/x.git', 'git.example.org'),
    ('https://tok:en@github.com/me/x.git', 'github.com'), ('/srv/tasks.git', None), ('file:///srv/x.git', None),
    ('../x.git', None), ('myalias:x.git', None), ('C:\\x', None), ('', None)])
def test_the_host_of_a_remote(url, host):
    assert gittw.remote_host(url) == host


@pytest.fixture
def clock(stations, monkeypatch):
    a, _ = stations
    monkeypatch.setattr(gittw, 'remote_host', lambda url: 'git.example.org')
    calls = []

    def check(skew, before=''):
        monkeypatch.setattr(gittw, 'clock_skew', lambda host: calls.append(host) or skew)
        return gittw.clock_notes(a.path, before)
    check.calls, check.station = calls, a
    return check


def test_a_fast_or_slow_clock_is_named_with_its_error(clock):
    [n] = clock(181)
    assert '3 min fast' in n and 'git.example.org' in n
    [n] = clock(-7300)
    assert '2 h slow' in n


def test_a_right_clock_is_checked_once_a_day_and_a_wrong_one_every_time(clock):
    assert clock(181) and clock(181) and len(clock.calls) == 2
    assert clock(20) == [] and clock(20) == [] and len(clock.calls) == 3


def test_no_answer_says_nothing_and_is_tried_again(clock):
    assert clock(None) == [] and clock(None) == [] and len(clock.calls) == 2


def test_it_can_be_turned_off(clock):
    (clock.station.path / 'local.rc').write_text('gittw.clock_check = no\n')
    assert clock(999) == [] and clock.calls == []


def future_commit(st, secs):
    st.gittw('setup')
    when = f'{int(time.time()) + secs} +0000'
    (st.path / 'note').write_text('x')
    st.git('add', '-A')
    run(['git', '-C', str(st.path), 'commit', '-qm', f'x\n\nStation: {st.name}'],
        dict(st.env, GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when))
    st.git('push', '-q')


def test_a_pulled_commit_from_the_future_is_noticed_without_a_host(stations):
    a, b = stations
    future_commit(b, 600)
    out = a.gittw('sync').stdout
    assert "from b" in out and 'ahead' in out and 'one of the two clocks' in out
    assert 'ahead' not in a.gittw('sync').stdout, 'only when it arrives'


def test_the_other_clock_is_blamed_when_this_one_is_known_right(stations, monkeypatch):
    a, b = stations
    before = a.git('rev-parse', 'HEAD').strip()
    future_commit(b, 600)
    a.git('pull', '-q', '--rebase')
    monkeypatch.setattr(gittw, 'remote_host', lambda url: 'git.example.org')
    monkeypatch.setattr(gittw, 'clock_skew', lambda host: 0)
    [n] = gittw.clock_notes(a.path, before)
    assert "b's clock" in n and 'fast' in n


def test_ordinary_syncs_say_nothing_about_clocks(stations):
    a, b = stations
    b.task('add', '--', 'y'); b.gittw('sync')
    assert 'clock' not in a.gittw('sync').stdout


def test_a_pulled_commit_without_trailers_is_fine(stations):
    a, b = stations
    before = a.git('rev-parse', 'HEAD').strip()
    (b.path / 'note').write_text('x')
    b.git('add', 'note'); b.git('commit', '-qm', 'by hand'); b.git('push', '-q')
    assert a.gittw('sync').returncode == 0
    assert gittw.clock_notes(a.path, before) == []
    assert ' by hand\n' in a.gittw('log').stdout


@pytest.mark.parametrize('sep', ['\u2028', '\x85'])
def test_a_unicode_line_separator_in_a_description_does_not_split_the_task(tmp_path, sep):
    f = tmp_path / 'pending.data'
    one = line(U1, f'before{sep}after', 1)
    f.write_text(one + '\n', encoding='utf-8')
    assert gittw._read_lines(f) == [one]
    assert gittw.merge_data([], gittw._read_lines(f), [])[0] == [one]


class FakeHTTPS:
    """http.client.HTTPSConnection, answering from a list: an exception to raise, or response headers."""
    answers, paths = [], []

    def __init__(self, host, timeout, context):
        self.answer = self.answers.pop(0)

    def connect(self):
        if isinstance(self.answer, Exception):
            raise self.answer

    def request(self, method, path):
        self.paths.append((method, path))

    def getresponse(self):
        return self

    def getheader(self, name):
        return self.answer.get(name)

    def close(self):
        pass


def http_date(offset):
    from email.utils import formatdate
    return formatdate(time.time() + offset, usegmt=True)


@pytest.mark.parametrize('answers, want', [
    ([{'Date': 0}], 0), ([{'Date': -181}], 181), ([{'Date': 300}], -300),
    ([{'Date': -500, 'Age': '500'}], 0), ([{}], None), ([{'Date': 'rubbish'}], None),
    ([TimeoutError()], None), ([OSError('no network')], None),
    ([__import__('ssl').SSLError('CERTIFICATE_VERIFY_FAILED'), {'Date': -9e6}], 9e6),
    ([__import__('ssl').SSLError('WRONG_VERSION_NUMBER')], None)])
def test_the_skew_comes_from_the_hosts_date(monkeypatch, answers, want):
    import http.client
    monkeypatch.setattr(http.client, 'HTTPSConnection', FakeHTTPS)
    # the dates are made here, not in the list above: pytest builds that when it loads the file, a minute
    # before this runs in a full suite
    FakeHTTPS.answers = [dict(x, Date=http_date(x['Date'])) if isinstance(x, dict) and isinstance(x.get('Date'), (int, float))
                         else x for x in answers]
    FakeHTTPS.paths = []
    got = gittw.clock_skew('git.example.org')
    assert got is None if want is None else abs(got - want) < 30
    assert all(m == 'HEAD' and p != '/' for m, p in FakeHTTPS.paths), 'a cacheable page has an old Date'
