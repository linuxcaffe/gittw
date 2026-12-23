"""Sharing a group: people with their own ~/.task and no repo in common but the group's. Real `task`,
real `gittw`, a throwaway bare remote. Never touches ~/.task or the network."""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
GITTW = ROOT / 'gittw.py'
spec = importlib.util.spec_from_file_location('gittw', GITTW)
gittw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gittw)

pytestmark = pytest.mark.skipif(not shutil.which('task'), reason='needs task')


class Station:
    def __init__(self, tmp, user, name, clone=None):
        self.user, self.path = user, tmp / name
        self.home = tmp / f'home-{name}'
        self.home.mkdir()
        rc = self.home / 'taskrc'
        rc.write_text(f'data.location={self.path}\nhooks=off\nconfirmation=no\ngc=off\nrecurrence=off\nbulk=0\n'
                      f'verbose=nothing\nnews.version=2.6.0\nuda.estimate.type=string\ninclude {ROOT}/share.rc\n')
        self.env = dict(os.environ, TASKRC=str(rc), HOME=str(self.home), TW_TASK_DIR=str(self.path),
                        GIT_CONFIG_GLOBAL=str(self.home / 'gitconfig'), GIT_CONFIG_NOSYSTEM='1',
                        GIT_TERMINAL_PROMPT='0')
        self.env.pop('TASKDATA', None)
        (self.home / 'gitconfig').write_text('[user]\nname = Real Name\nemail = real@example.com\n')
        self.run('git', *(['clone', '-q', str(clone)] if clone else ['init', '-q', '-b', 'main']), str(self.path))
        (self.path / '.gitignore').write_text('local.rc\nundo.data\nbacklog.data\n*.lock\n')
        (self.path / 'local.rc').write_text(f'gittw.device = {name}\ngittw.user = {user}\ngittw.clock_check = no\n')

    def run(self, *argv):
        return subprocess.run(argv, capture_output=True, text=True, env=self.env, stdin=subprocess.DEVNULL)

    def task(self, *args):
        r = self.run('task', *args)
        assert r.returncode == 0, r.stdout + r.stderr
        return r.stdout

    def gittw(self, *args, ok=True):
        r = self.run(sys.executable, str(GITTW), *args)
        assert not ok or r.returncode == 0, r.stdout + r.stderr
        return r

    def sync(self, ok=True):
        r = self.gittw('sync', ok=ok)
        return r.stdout + r.stderr

    def tasks(self):
        return {t['description']: t for t in json.loads(self.task('export') or '[]')}

    def get(self, description):
        return self.tasks()[description]

    def mod(self, description, *args):
        self.task(self.get(description)['uuid'], *args)

    def open(self):
        return sorted(d for d, t in self.tasks().items() if t['status'] in ('pending', 'waiting'))


def tick():
    time.sleep(1.1)                                   # Taskwarrior's `modified` counts seconds


@pytest.fixture
def remote(tmp_path):
    r = tmp_path / 'dev.git'
    subprocess.run(['git', 'init', '-q', '--bare', '-b', 'main', str(r)], check=True)
    return r


@pytest.fixture
def two(tmp_path, remote):
    """djp and sam, both in group dev, which has one task."""
    djp, sam = Station(tmp_path, 'djp', 'yoga'), Station(tmp_path, 'sam', 'attic')
    djp.task('add', 'private thing')
    djp.task('add', 'shared', 'group:dev', 'project:tw')
    djp.gittw('group', 'create', 'dev', str(remote), '--yes')
    sam.task('add', "sam's own")
    sam.gittw('group', 'join', 'dev', str(remote), '--yes')
    return djp, sam


def in_remote(remote, path='.'):
    if path == '.':
        return subprocess.run(['git', '-C', str(remote), 'log', '-p', '--format=fuller', 'main'],
                              capture_output=True, text=True).stdout
    return subprocess.run(['git', '-C', str(remote), 'show', f'main:{path}'], capture_output=True, text=True).stdout


def put(remote, tmp_path, path, text):
    """Someone writes to the group's repo by hand."""
    w = tmp_path / f'by-hand-{time.time_ns()}'
    run = lambda *a: subprocess.run(a, check=True, capture_output=True)
    run('git', 'clone', '-q', str(remote), str(w))
    (w / path).write_text(text)
    run('git', '-C', str(w), '-c', 'user.name=x', '-c', 'user.email=x@x', 'commit', '-qam', 'by hand')
    run('git', '-C', str(w), 'push', '-q')


# ── what goes out, and what doesn't ──────────────────────────────────────────

def test_only_the_groups_tasks_travel(two, remote):
    djp, sam = two
    assert djp.open() == ['private thing', 'shared'] and sam.open() == ["sam's own", 'shared']
    assert sam.get('shared')['project'] == 'tw' and sam.get('shared')['group'] == 'dev'
    everything = in_remote(remote)
    assert 'private thing' not in everything and "sam's own" not in everything
    assert 'real@example.com' not in everything and 'Real Name' not in everything


def test_personal_fields_stay_and_survive(two, remote):
    djp, sam = two
    djp.mod('shared', 'modify', 'wait:someday', 'estimate:3h')
    djp.sync()
    sam.sync()
    assert 'wait' not in sam.get('shared') and 'estimate' not in sam.get('shared')
    assert sam.get('shared')['status'] == 'pending'
    assert 'wait:' not in in_remote(remote) and 'estimate' not in in_remote(remote)
    tick()
    sam.mod('shared', 'modify', 'due:2027-01-01', '+roof')
    sam.sync()
    djp.sync()
    t = djp.get('shared')
    assert t['due'] and t['tags'] == ['roof'] and t['estimate'] == '3h' and t['wait']


def test_a_change_to_a_personal_field_alone_sends_nothing(two, remote):
    djp, _ = two
    before = in_remote(remote, 'pending.data')
    tick()
    djp.mod('shared', 'modify', 'estimate:1h')
    assert 'nothing new' in djp.sync()
    assert in_remote(remote, 'pending.data') == before


def test_private_tag_and_recurring_templates_never_go(two, remote):
    djp, sam = two
    djp.task('add', 'secret', 'group:dev', '+private')
    djp.task('add', 'template', 'group:dev', 'due:tomorrow', 'recur:weekly')
    djp.sync()
    sam.sync()
    # By UUID: Taskwarrior 2.7 makes the first instance at once, and an instance is shared as any task
    lines = (djp.path / 'pending.data').read_text().splitlines()
    home = [l.split(' uuid:"')[1][:36] for l in lines if 'description:"secret"' in l or 'status:"recurring"' in l]
    assert len(home) == 2 and not any(u in in_remote(remote) for u in home)
    assert 'secret' not in in_remote(remote)
    assert [d for d in sam.open() if d != 'template'] == ["sam's own", 'shared']


def test_a_dependency_on_a_private_task_stays_here(two, remote):
    djp, sam = two
    djp.task('add', 'also shared', 'group:dev')
    private, also = djp.get('private thing')['uuid'], djp.get('also shared')['uuid']
    djp.mod('shared', 'modify', f'depends:{private},{also}')
    assert 'depends on a task outside the group' in djp.sync()
    sam.sync()
    assert sam.get('shared')['depends'] == [also] and private not in in_remote(remote)
    tick()
    sam.mod('shared', 'modify', f'depends:-{also}', 'due:2027-01-01')
    sam.sync()
    djp.sync()
    assert djp.get('shared')['depends'] == [private] and djp.get('shared')['due']


# ── working on the same tasks ────────────────────────────────────────────────

def test_both_edit_one_task(two):
    djp, sam = two
    djp.mod('shared', 'modify', 'due:2027-01-01')
    tick()
    sam.mod('shared', 'annotate', 'say "hi" [x] back\\slash é 🎯')
    sam.mod('shared', 'modify', 'user:sam')
    djp.sync()
    sam.sync()
    djp.sync()
    a, b = djp.get('shared'), sam.get('shared')
    for t in (a, b):
        t.pop('id'), t.pop('urgency')
    assert a == b and a['due'] and a['user'] == 'sam' and a['annotations'][0]['description'].endswith('é 🎯')
    assert 'nothing new' in djp.sync() and 'nothing new' in sam.sync()


def test_start_and_done_reach_the_other(two):
    djp, sam = two
    sam.mod('shared', 'start')
    sam.sync()
    djp.sync()
    assert djp.get('shared')['start']
    tick()
    djp.mod('shared', 'annotate', 'while sam finishes it')
    sam.mod('shared', 'done')
    sam.sync()
    djp.sync()
    sam.sync()
    for st in two:
        t = st.get('shared')
        assert t['status'] == 'completed' and 'start' not in t and t['annotations']


def test_new_tasks_from_both_at_once(two):
    djp, sam = two
    djp.task('add', 'from djp', 'group:dev')
    sam.task('add', 'from sam', 'group:dev', 'user:djp')
    djp.sync()
    assert '1 task newly shared, 1 received' in sam.sync()
    djp.sync()
    assert djp.open() == ['from djp', 'from sam', 'private thing', 'shared']
    assert sam.open() == ['from djp', 'from sam', "sam's own", 'shared']
    assert djp.task('_get', '1.description').strip() == 'private thing', 'ids stay put'


def test_history_names_who_really_did_it(two):
    djp, sam = two
    sam.mod('shared', 'modify', 'due:2027-01-01')
    sam.sync()
    djp.sync()
    changes = json.loads(djp.gittw('history', djp.get('shared')['uuid'], '--json').stdout)['changes']
    [c] = [c for c in changes if 'due' in json.dumps(c)]
    assert (c['user'], c['station']) == ('sam', 'attic')


# ── leaving ──────────────────────────────────────────────────────────────────

def test_taking_a_task_out_deletes_the_others_copy_but_loses_nothing(two):
    djp, sam = two
    sam.mod('shared', 'modify', 'estimate:2h')
    djp.mod('shared', 'modify', 'group:')
    assert '1 task taken out' in djp.sync()
    out = sam.sync()
    assert 'no longer shared with you' in out and 'shared' in out
    assert djp.open() == ['private thing', 'shared'] and sam.open() == ["sam's own"]
    t = sam.get('shared')
    assert t['status'] == 'deleted' and t['estimate'] == '2h' and 'group' not in t
    djp.sync(), sam.sync()
    assert djp.open() == ['private thing', 'shared']
    tick()
    djp.mod('shared', 'modify', 'group:dev')          # shared again after all
    djp.sync(), sam.sync()
    assert sam.open() == ["sam's own", 'shared'] and sam.get('shared')['estimate'] == '2h'


def test_taking_out_wins_over_an_edit_which_is_kept_here(two):
    djp, sam = two
    sam.mod('shared', 'modify', 'due:2027-01-01')
    sam.sync()
    tick()
    djp.mod('shared', 'modify', 'group:')
    djp.sync()
    t = djp.get('shared')
    assert t['due'] and 'group' not in t and t['status'] == 'pending'
    sam.sync()
    assert sam.open() == ["sam's own"]


def test_private_tag_takes_a_shared_task_out(two, remote):
    djp, sam = two
    djp.mod('shared', 'modify', '+private')
    djp.sync(), sam.sync()
    assert 'shared' not in in_remote(remote, 'pending.data') and sam.open() == ["sam's own"]


def test_a_task_missing_here_is_not_taken_out_for_everyone(two):
    """An old backup restored, or the data files emptied."""
    djp, sam = two
    (djp.path / 'pending.data').write_text('')
    djp.sync(), sam.sync()
    assert djp.open() == ['shared'] and sam.open() == ["sam's own", 'shared']


def test_a_finished_task_purged_here_stays_purged(two):
    djp, sam = two
    djp.mod('shared', 'delete')
    djp.sync()
    djp.task('status:deleted', 'purge')
    djp.sync()
    assert 'shared' not in djp.tasks()
    sam.sync()
    assert sam.get('shared')['status'] == 'deleted'


def test_leave_keeps_the_tasks(two):
    djp, sam = two
    sam.gittw('group', 'leave', 'dev')
    djp.mod('shared', 'modify', 'due:2027-01-01')
    djp.sync(), sam.sync()
    assert sam.get('shared')['group'] == 'dev' and 'due' not in sam.get('shared')
    assert "this station isn't in it" in sam.gittw('group').stdout


# ── one person, two stations, both in the group ──────────────────────────────

@pytest.fixture
def three(tmp_path, remote, two):
    djp, sam = two
    own = tmp_path / 'own.git'
    subprocess.run(['git', 'init', '-q', '--bare', '-b', 'main', str(own)], check=True)
    djp.gittw('remote', 'add', str(own), ok=False)
    djp.run('git', '-C', str(djp.path), 'remote', 'add', 'origin', str(own))
    djp.gittw('push', '--set-upstream')
    djp.sync()
    s5 = Station(tmp_path, 'djp', 's5', clone=own)
    s5.gittw('group', 'join', 'dev', str(remote), '--yes')
    return djp, s5, sam


def settle(*stations):
    for _ in range(2):
        for s in stations:
            s.sync()


def same_everywhere(*stations):
    views = []
    for s in stations:
        t = dict(s.get('shared'))
        t.pop('id'), t.pop('urgency')
        views.append(t)
    assert all(v == views[0] for v in views), views
    return views[0]


def test_two_routes_settle(three, remote):
    djp, s5, sam = three
    sam.mod('shared', 'modify', '+sam')
    tick()
    s5.mod('shared', 'modify', '+phone')
    tick()
    djp.mod('shared', 'modify', '+laptop')
    settle(sam, s5, djp)
    t = same_everywhere(djp, s5, sam)
    assert sorted(t['tags']) == ['laptop', 'phone', 'sam']
    before = in_remote(remote, 'pending.data')
    settle(sam, s5, djp)
    assert in_remote(remote, 'pending.data') == before, 'nothing keeps bouncing'
    for s in three:
        uuids = [l for f in gittw.DATA_FILES for l in gittw._read_lines(s.path / f) if 'description:"shared"' in l]
        assert len(uuids) == 1


def test_taking_out_on_one_station_doesnt_delete_it_on_the_other(three):
    djp, s5, sam = three
    djp.mod('shared', 'modify', 'group:')
    djp.sync()
    s5.sync()
    sam.sync()
    settle(djp, s5, sam)
    assert 'shared' in djp.open() and 'shared' in s5.open() and 'shared' not in sam.open()


# ── trouble ──────────────────────────────────────────────────────────────────

def test_stopped_between_the_push_and_our_files_nothing_is_undone(two, monkeypatch):
    djp, sam = two
    sam.mod('shared', 'modify', 'due:2027-01-01')
    sam.sync()
    djp.task('add', 'mine', 'group:dev')
    for k in ('TASKRC', 'HOME', 'TW_TASK_DIR', 'GIT_CONFIG_GLOBAL', 'GIT_CONFIG_NOSYSTEM'):
        monkeypatch.setenv(k, djp.env[k])
    monkeypatch.setattr(gittw.Group, 'take', lambda *a: (_ for _ in ()).throw(KeyboardInterrupt()))
    with pytest.raises(KeyboardInterrupt):
        gittw.Group('dev', djp.path).sync()
    assert 'due' not in djp.get('shared')
    djp.sync(), sam.sync()
    assert djp.get('shared')['due'] and sam.get('shared')['due'] and 'mine' in sam.open()


def test_a_push_that_loses_the_race_is_done_again(two, monkeypatch):
    djp, sam = two
    djp.task('add', 'from djp', 'group:dev')
    sam.task('add', 'from sam', 'group:dev')
    for k in ('TASKRC', 'HOME', 'TW_TASK_DIR', 'GIT_CONFIG_GLOBAL', 'GIT_CONFIG_NOSYSTEM'):
        monkeypatch.setenv(k, djp.env[k])
    push, raced = gittw.Group.push, []
    def slow(self, commit):
        if not raced:
            raced.append(sam.sync())
        return push(self, commit)
    monkeypatch.setattr(gittw.Group, 'push', slow)
    gittw.Group('dev', djp.path).sync()
    sam.sync()
    assert raced and 'from sam' in djp.open() and 'from djp' in sam.open()


def test_a_task_edited_while_the_sync_runs_keeps_the_edit(two, monkeypatch):
    djp, sam = two
    sam.mod('shared', 'modify', 'due:2027-01-01')
    sam.sync()
    for k in ('TASKRC', 'HOME', 'TW_TASK_DIR', 'GIT_CONFIG_GLOBAL', 'GIT_CONFIG_NOSYSTEM'):
        monkeypatch.setenv(k, djp.env[k])
    take = gittw.Group.take
    def late(self, *a):
        djp.mod('shared', 'modify', '+meanwhile')
        return take(self, *a)
    monkeypatch.setattr(gittw.Group, 'take', late)
    gittw.Group('dev', djp.path).sync()
    monkeypatch.undo()
    assert djp.get('shared')['due'] and djp.get('shared')['tags'] == ['meanwhile']
    djp.sync(), sam.sync()
    assert sam.get('shared')['tags'] == ['meanwhile']


def test_rewritten_history_stops_this_group_only(two, remote, tmp_path):
    djp, _ = two
    tree = subprocess.run(['git', '-C', str(remote), 'rev-parse', 'main^{tree}'], capture_output=True, text=True).stdout.strip()
    new = subprocess.run(['git', '-C', str(remote), '-c', 'user.name=x', '-c', 'user.email=x@x', 'commit-tree', tree,
                          '-m', 'rewritten'], capture_output=True, text=True).stdout.strip()
    subprocess.run(['git', '-C', str(remote), 'update-ref', 'refs/heads/main', new], check=True)
    r = djp.gittw('sync', ok=False)
    assert r.returncode == 1 and 'history was rewritten' in r.stderr and djp.open() == ['private thing', 'shared']


def test_an_unreachable_group_fails_the_sync_but_says_the_rest_is_fine(two, remote):
    djp, _ = two
    remote.rename(remote.with_name('gone.git'))
    r = djp.gittw('sync', ok=False)
    assert r.returncode == 1 and 'not synced: group dev' in r.stderr
    assert djp.run('git', '-C', str(djp.path), 'status', '--porcelain').stdout == ''


U = '44444444-0000-4000-8000-00000000000%d'


def test_lines_that_would_break_task_are_kept_out_and_left_alone(two, remote, tmp_path):
    djp, sam = two
    bad = [f'[description:"bad date" due:"tomorrow" entry:"1700000000" status:"pending" uuid:"{U % 1}"]',
           f'[description:"bad status" entry:"1700000000" status:"recurring" uuid:"{U % 2}"]',
           f'[entry:"1700000000" status:"pending" uuid:"{U % 3}"]',
           f'[depends:"nope" description:"bad dep" entry:"1700000000" status:"pending" uuid:"{U % 4}"]',
           'include /tmp/evil.rc', '<<<<<<< HEAD']
    good = f'[description:"by hand" entry:"1700000000" hooks:"x" status:"pending" uuid:"{U % 5}"]'
    put(remote, tmp_path, 'pending.data', in_remote(remote, 'pending.data') + '\n'.join(bad + [good]) + '\n')
    out = sam.sync()
    assert "6 task lines in group dev can't be read here" in out
    assert sam.open() == ['by hand', "sam's own", 'shared'] and 'hooks' not in sam.get('by hand')
    assert sam.get('by hand')['group'] == 'dev', 'else the next sync would take it out'
    tick()
    sam.mod('shared', 'modify', 'due:2027-01-01')
    sam.sync()
    kept = in_remote(remote, 'pending.data')
    assert all(l in kept for l in bad) and 'hooks:"x"' in kept


def test_a_group_cant_overwrite_a_private_task(two, remote, tmp_path):
    djp, sam = two
    u = djp.get('private thing')['uuid']
    put(remote, tmp_path, 'pending.data', in_remote(remote, 'pending.data') +
        f'[description:"taken over" entry:"1700000000" group:"dev" modified:"2000000000" status:"pending" uuid:"{u}"]\n')
    for _ in range(2):
        assert 'yours is private' in djp.sync()
        assert djp.open() == ['private thing', 'shared']
    assert 'taken over' in in_remote(remote, 'pending.data')


# ── create and join ──────────────────────────────────────────────────────────

def test_nothing_is_sent_without_a_yes(tmp_path, remote):
    djp = Station(tmp_path, 'djp', 'yoga')
    djp.task('add', 'shared', 'group:dev', 'project:tw')
    r = djp.gittw('group', 'create', 'dev', str(remote), ok=False)
    assert r.returncode == 1 and '1 of your tasks is in group:dev' in r.stdout and 'nothing was sent' in r.stderr
    assert subprocess.run(['git', '-C', str(remote), 'branch'], capture_output=True, text=True).stdout == ''
    assert 'shared' in r.stdout and gittw.joined_groups(djp.path) == []
    djp.gittw('group', 'create', 'dev', str(remote), '--yes')     # and a refusal leaves nothing behind


def test_create_and_join_refuse_the_wrong_repo(two, remote, tmp_path):
    djp, sam = two
    lena = Station(tmp_path, 'lena', 'desk')
    assert 'already has something' in lena.gittw('group', 'create', 'x', str(remote), '--yes', ok=False).stderr
    assert 'holds group dev, not house' in lena.gittw('group', 'join', 'house', str(remote), '--yes', ok=False).stderr
    assert 'already in group' in sam.gittw('group', 'join', 'dev', str(remote), '--yes', ok=False).stderr
    assert "can't reach" in lena.gittw('group', 'join', 'dev', str(tmp_path / 'no.git'), '--yes', ok=False).stderr
    assert "can't be a group's name" in lena.gittw('group', 'join', '../x', str(remote), '--yes', ok=False).stderr
    (lena.path / 'local.rc').write_text('gittw.device = desk\n')
    assert 'say who you are' in lena.gittw('group', 'join', 'dev', str(remote), '--yes', ok=False).stderr
    assert gittw.joined_groups(lena.path) == []


def test_the_list(two):
    djp, _ = two
    djp.task('add', 'typo', 'group:dve')
    djp.sync()
    out = djp.gittw('group').stdout
    assert re.search(r'^dev: 1 open task;', out, re.M) and 'djp@yoga (this one) synced' in out and 'sam@attic synced' in out
    assert "dve: 1 open task; this station isn't in it" in out


def test_nothing_of_the_group_repo_is_tracked_at_home(two):
    djp, _ = two
    assert 'gittw-groups' not in djp.run('git', '-C', str(djp.path), 'ls-files').stdout
