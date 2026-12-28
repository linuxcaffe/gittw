"""Groups: on-add_zz-gittw.py with real `task` and hooks on, share.rc's reports, `gittw unshared`.
A throwaway task dir; never touches ~/.task."""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
HOOK = ROOT / 'on-add_zz-gittw.py'
spec = importlib.util.spec_from_file_location('gittw_on_add', HOOK)
hook = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hook)

needs_task = pytest.mark.skipif(not shutil.which('task'), reason='needs task')


@pytest.fixture
def box(tmp_path):
    d = tmp_path / 'task'
    (d / 'hooks').mkdir(parents=True)
    (d / 'config').mkdir()
    shutil.copy(HOOK, d / 'hooks')
    shutil.copy(ROOT / 'share.rc', d / 'config')
    rc = tmp_path / 'taskrc'
    rc.write_text(f'data.location={d}\nconfirmation=no\ngc=off\nnews.version=2.6.0\n'
                  f'include {d}/config/share.rc\ninclude {d}/local.rc\n')
    (d / 'local.rc').write_text('gittw.user = sam\n')
    return Box(d, dict(os.environ, TASKRC=str(rc), TW_TASK_DIR=str(d), HOME=str(tmp_path)))


class Box:
    def __init__(self, path, env):
        self.path, self.env = path, env
        self.env.pop('TASKDATA', None)

    def rules(self, text, name='config/gittw.rc'):
        with open(self.path / name, 'a') as f:
            f.write(text + '\n')

    def run(self, *argv):
        return subprocess.run(argv, capture_output=True, text=True, env=self.env, stdin=subprocess.DEVNULL)

    def task(self, *args):
        r = self.run('task', *args)
        assert r.returncode == 0, r.stdout + r.stderr
        return r.stdout + r.stderr

    def gittw(self, *args):
        return self.run(sys.executable, str(ROOT / 'gittw.py'), *args)

    def groups(self):
        out = self.run('task', 'rc.hooks=off', 'rc.verbose=nothing', 'export').stdout
        return {t['description']: t.get('group') for t in json.loads(out)}

    def listed(self, report):
        r = self.run('task', 'rc.verbose=nothing', f'rc.report.{report}.columns=description',
                     f'rc.report.{report}.labels=D', f'rc.report.{report}.sort=description+', report)
        return r.stdout.split()


# ── the rules ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize('term, task, want', [
    ('project:tw', {'project': 'tw'}, True),
    ('project:tw', {'project': 'tw.web.menu'}, True),
    ('project:tw', {'project': 'tw2nb'}, False),
    ('project:tw', {'project': 'tw-web'}, False),
    ('pro:tw', {'project': 'tw.web'}, True),
    ('project.is:tw', {'project': 'tw.web'}, False),
    ('project.is:tw', {'project': 'tw'}, True),
    ('project:tw', {}, False),
    ('+dev', {'tags': ['a', 'dev']}, True),
    ('+dev', {'tags': ['develop']}, False),
    ('+dev', {}, False),
    ('desc.has:GitTW', {'description': 'fix gittw sync'}, True),
    ('due:today', {'due': 'x'}, None),
    ('project:', {'project': ''}, None),
    ('+', {'tags': ['']}, None),
    ('dev', {'description': 'dev'}, None),
])
def test_terms(term, task, want):
    assert hook.auto_term(term, task) is want


def test_rules_in_order_and_local_rc_wins(tmp_path):
    (tmp_path / 'config').mkdir()
    (tmp_path / 'config' / 'gittw.rc').write_text(
        'gittw.autocommit = yes\n# group.no.auto = +x\ngroup.dev.auto = project:tw , +dev  # mine\ngroup.house.auto=+dev\n')
    assert hook.auto_rules(hook.AUTO, str(tmp_path)) == [('dev', ['project:tw', '+dev']), ('house', ['+dev'])]
    assert hook.group_for({'tags': ['dev']}, hook.auto_rules(hook.AUTO, str(tmp_path))) == ('dev', '+dev')
    (tmp_path / 'local.rc').write_text('group.dev.auto =\n')       # off on this station
    assert hook.group_for({'tags': ['dev']}, hook.auto_rules(hook.AUTO, str(tmp_path))) == ('house', '+dev')


# ── the hook ─────────────────────────────────────────────────────────────────

def filter_hook(line, d):
    r = subprocess.run([sys.executable, str(HOOK)], input=line.encode(), capture_output=True,
                       env=dict(os.environ, TW_TASK_DIR=str(d)))
    assert r.returncode == 0 and not r.stderr
    return r.stdout.decode()


def test_passes_through_byte_for_byte_without_a_match(tmp_path):
    line = '{"description":"caf\\u00e9 ☕", "status":"pending","project":"home"}\n'
    assert filter_hook(line, tmp_path) == line
    (tmp_path / 'local.rc').write_text('group.dev.auto = project:tw\n')
    assert filter_hook(line, tmp_path) == line
    assert filter_hook('not json\n', tmp_path) == 'not json\n'


@pytest.mark.parametrize('extra', [{'status': 'recurring', 'recur': 'weekly'}, {'rtemplate': 'x'}, {'r': 'P7D'},
                                   {'parent': 'x'}, {'status': 'completed'}])
def test_leaves_recurring_and_logged_tasks_alone(tmp_path, extra):
    (tmp_path / 'local.rc').write_text('group.dev.auto = project:tw\n')
    line = json.dumps({'description': 'x', 'status': 'pending', 'project': 'tw', **extra}) + '\n'
    assert filter_hook(line, tmp_path) == line


@needs_task
def test_add_stamps_the_group_and_says_so(box):
    box.rules('group.dev.auto = project:tw, +dev')
    out = box.task('add', 'project:tw.web', '--', 'match 🎯 "quoted"')
    assert 'gittw: group:dev (project:tw)' in out
    box.task('add', 'project:home', '--', 'nomatch')
    box.task('add', 'project:tw', 'group:house', '--', 'typed')
    box.task('add', 'project:tw', '+private', '--', 'kept')
    assert box.groups() == {'match 🎯 "quoted"': 'dev', 'nomatch': None, 'typed': 'house', 'kept': None}


@needs_task
def test_modify_never_shares(box):
    box.rules('group.dev.auto = project:tw')
    box.task('add', 'project:home', '--', 'moved')
    box.task('1', 'modify', 'project:tw')
    assert box.groups() == {'moved': None}
    box.task('1', 'modify', 'group:dev')
    assert box.groups() == {'moved': 'dev'}


# ── reports ──────────────────────────────────────────────────────────────────

@needs_task
def test_reports(box):
    for args in (['one', 'group:dev', 'user:sam'], ['two', 'group:dev', 'user:claude', '+review'],
                 ['three', 'group:house'], ['four'], ['five', '+private']):
        box.task('add', *args)
    assert box.listed('share') == ['one', 'three', 'two']
    assert box.listed('mine') == ['one']
    assert box.listed('others') == ['two']
    assert box.listed('unclaimed') == ['three']
    assert box.listed('review') == ['two']
    assert box.listed('unshared') == ['four']
    for report in ('share', 'mine', 'others', 'unclaimed', 'review', 'unshared'):
        box.task(report)                # as shipped: its own columns, labels and sort


@needs_task
def test_mine_is_empty_without_a_user(box):
    (box.path / 'local.rc').write_text('')
    box.task('add', 'unassigned', 'group:dev')
    box.task('add', 'theirs', 'group:dev', 'user:sam')
    assert box.listed('mine') == []


# ── gittw unshared ───────────────────────────────────────────────────────────

@needs_task
def test_unshared_lists_what_the_rules_match(box):
    assert 'No rules yet' in box.gittw('unshared').stdout
    box.task('add', 'old', 'project:tw.web')
    box.task('add', 'older', 'project:tw')
    box.task('add', 'private', 'project:tw', '+private')
    box.task('add', 'lookalike', 'project:tw2nb')
    box.rules('group.dev.auto = project:tw, due:today')
    box.task('add', 'new', 'project:tw')
    r = box.gittw('unshared')
    assert r.returncode == 0 and "'due:today' isn't a term" in r.stderr
    assert '2 tasks for group:dev' in r.stdout
    assert [l.split()[-1] for l in r.stdout.splitlines() if 'tw' in l.split()[1:2] + l.split()[2:3]
            or 'tw.web' in l.split()] == ['older', 'old']
    assert 'lookalike' not in r.stdout and 'private' not in r.stdout and 'new' not in r.stdout
    assert [t['description'] for t in json.loads(box.gittw('unshared', '--json').stdout)] == ['old', 'older']
    box.task('1', '2', 'modify', 'group:dev')
    assert box.gittw('unshared').stdout.startswith('Nothing')
