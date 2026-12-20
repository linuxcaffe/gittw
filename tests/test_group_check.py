"""`gittw group check`: shared tasks that need attention. Never touches ~/.task."""
import json

import pytest

from test_group_sync import pytestmark, remote, two  # noqa: F401


def kinds(st, *args):
    data = json.loads(st.gittw('group', 'check', '--json', *args).stdout)
    return sorted((i['kind'], i['description']) for i in data['dev'])


def age(st, description, days):
    """As if it was last touched that long ago."""
    import re
    import time
    p = st.path / 'pending.data'
    p.write_text('\n'.join(re.sub(r'modified:"\d+"', f'modified:"{int(time.time()) - days * 86400 - 60}"', l)
                           if f'description:"{description}"' in l else l for l in p.read_text().split('\n')))


def test_nothing_to_say(two):
    djp, _ = two
    assert 'Group dev: nothing needs attention.' in djp.gittw('group', 'check').stdout


def test_blocked_by_a_private_task_until_its_done_or_shared(two):
    djp, sam = two
    djp.mod('shared', 'modify', f"depends:{djp.get('private thing')['uuid']}")
    djp.sync(), sam.sync()
    assert kinds(djp) == [('blocked', 'shared')] and kinds(sam) == []
    out = djp.gittw('group', 'check').stdout
    assert 'waits for' in out and 'private thing' in out and 'modify group:dev' in out
    djp.mod('private thing', 'modify', 'group:dev')
    assert kinds(djp) == []
    djp.mod('private thing', 'modify', 'group:')
    djp.mod('private thing', 'done')
    assert kinds(djp) == []


def test_a_name_no_one_goes_by(two):
    djp, _ = two
    djp.sync()                                        # now it knows sam has joined
    djp.mod('shared', 'modify', 'user:sma')
    assert kinds(djp) == [('unknown', 'shared')]
    for known in ('sam', 'djp', 'Sam'):
        djp.mod('shared', 'modify', f'user:{known}')
        assert kinds(djp) == []


@pytest.mark.parametrize('change, days, args, want', [
    (['user:djp'], 8, [], ['stale']), (['user:djp'], 6, [], []), (['user:djp'], 6, ['--days', '5'], ['stale']),
    ([], 30, [], []),                                 # nobody's: that's what `task unclaimed` is for
    (['user:djp', 'wait:someday'], 30, [], []), (['user:djp', 'scheduled:eoy+1y'], 30, [], []),
    (['user:djp', 'group:'], 30, [], []), (['user:djp', 'scheduled:2020-01-01'], 30, [], ['stale'])])
def test_claimed_and_untouched(two, change, days, args, want):
    djp, _ = two
    if change:
        djp.mod('shared', 'modify', *change)
    age(djp, 'shared', days)
    assert [k for k, _ in kinds(djp, *args)] == want


def test_finished_tasks_are_left_out(two):
    djp, _ = two
    djp.mod('shared', 'modify', 'user:nobody')
    djp.mod('shared', 'done')
    assert kinds(djp) == []


def test_groups_this_station_isnt_in(two, tmp_path):
    djp, _ = two
    assert "isn't in group house" in djp.gittw('group', 'check', 'house', ok=False).stderr
    djp.gittw('group', 'leave', 'dev')
    r = djp.gittw('group', 'check', ok=False)
    assert r.returncode == 1 and "isn't in any group" in r.stderr
