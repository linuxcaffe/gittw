"""`gittw news`: what others changed since you last looked. Never touches ~/.task."""
import json
import sys

from test_group_sync import GITTW, pytestmark, remote, settle, three, tick, two  # noqa: F401


def told(st, *args):
    data = json.loads(st.gittw('news', '--json', *args).stdout)
    return {t['description']: [x for c in t['changes'] for x in c['changes']] for t in data['tasks']}


def test_others_changes_once_and_never_your_own(two):
    djp, sam = two
    assert djp.gittw('news').stdout.startswith('No news')
    sam.mod('shared', 'modify', '+roof', 'user:djp')
    sam.task('add', 'from sam', 'group:dev')
    djp.task('add', 'from djp', 'group:dev')
    sam.sync(), djp.sync()
    assert told(djp, '--peek') == {'shared': ['+roof', 'user djp'], 'from sam': ['added']}
    out = djp.gittw('news').stdout
    assert '2 tasks changed by others since' in out and 'sam on attic: +roof; user djp' in out
    assert [l[0] for l in out.splitlines() if l[2:10].strip() and not l.startswith('      ')][1:] == ['*', ' '], 'yours first'
    assert 'from djp' not in out
    assert 'No news: nobody else changed a task since' in djp.gittw('news').stdout
    djp.sync()
    assert told(djp) == {}


def test_the_first_look_tells_what_is_there(two):
    _, sam = two
    assert told(sam) == {'shared': ['added']}


def test_a_rebase_of_what_was_told_doesnt_tell_it_again(three):
    """The sync after a look can rebase commits that weren't pushed: same news, other commit ids."""
    djp, s5, sam = three
    settle(djp, s5)
    told(djp)
    sam.mod('shared', 'modify', '+roof')
    sam.sync()
    s5.task('add', 'meanwhile on the phone')
    s5.sync()
    own = djp.run('git', '-C', str(djp.path), 'remote', 'get-url', 'origin').stdout.strip()
    djp.run('git', '-C', str(djp.path), 'remote', 'set-url', '--push', 'origin', '/nowhere')
    djp.task('add', 'a local commit')
    djp.gittw('sync', ok=False)                       # pulled; nothing pushed, so the groups weren't reached
    djp.run('git', '-C', str(djp.path), 'remote', 'set-url', '--push', 'origin', own)
    code = (f"import importlib.util as u; s=u.spec_from_file_location('g', {str(GITTW)!r}); g=u.module_from_spec(s); "
            f"s.loader.exec_module(g); g.Group('dev', g.Path({str(djp.path)!r})).sync()")
    r = djp.run(sys.executable, '-c', code)           # the group's change arrives, in an unpushed commit
    assert r.returncode == 0, r.stderr
    assert told(djp) == {'shared': ['+roof']}
    before = djp.run('git', '-C', str(djp.path), 'rev-parse', 'HEAD').stdout
    s5.task('add', 'more on the phone')
    s5.sync()
    djp.sync()
    assert djp.run('git', '-C', str(djp.path), 'merge-base', '--is-ancestor', before.strip(), 'HEAD').returncode, 'rebased'
    assert told(djp) == {}


def test_your_other_station_isnt_news(three):
    djp, s5, _ = three
    settle(djp, s5)
    told(djp)
    tick()
    s5.mod('shared', 'modify', '+phone')
    settle(s5, djp)
    assert told(djp) == {}


def test_without_a_name_every_other_station_is(three):
    djp, s5, _ = three
    settle(djp, s5)
    (djp.path / 'local.rc').write_text('gittw.device = yoga\ngittw.clock_check = no\n')
    told(djp)
    s5.task('add', 'from the phone')
    s5.sync()
    djp.run('git', '-C', str(djp.path), 'pull', '-q', '--rebase')
    assert told(djp) == {'from the phone': ['added']}


def test_a_damaged_marker_starts_over(two):
    _, sam = two
    (sam.path / '.git' / 'gittw-news.json').write_text('{"at": 5')
    assert told(sam) == {'shared': ['added']}
