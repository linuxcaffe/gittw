"""A newcomer's first gittw: nothing installed, nothing set up, then the README's Quick start. Never touches ~/.task."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

GITTW = Path(__file__).resolve().parent.parent / 'gittw.py'


class Station:
    def __init__(self, root, name, identity=True):
        self.home, self.task = root / name, root / name / '.task'
        self.task.mkdir(parents=True)
        (self.task / 'pending.data').write_text('')
        self.env = {'HOME': str(self.home), 'PATH': os.environ['PATH'], 'GIT_CONFIG_NOSYSTEM': '1'}
        if identity:
            self.identify()

    def identify(self):
        (self.home / '.gitconfig').write_text('[user]\nname = x\nemail = x@example.com\n[user]\nuseConfigOnly = true\n')

    def gittw(self, *args, **env):
        return subprocess.run([sys.executable, str(GITTW), *args], env={**self.env, **env}, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True)

    def git(self, *args):
        return subprocess.run(['git', '-C', str(self.task), *args], env=self.env, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def remote(tmp_path):
    subprocess.run(['git', 'init', '-q', '--bare', str(tmp_path / 'r.git')], check=True)
    return str(tmp_path / 'r.git')


def test_without_git(tmp_path):
    (tmp_path / 'bin').mkdir()
    r = Station(tmp_path, 'a').gittw('sync', PATH=str(tmp_path / 'bin'))
    assert r.returncode == 1 and "git isn't installed" in r.stderr and 'Traceback' not in r.stderr


@pytest.mark.parametrize('cmd', ['sync', 'setup', 'status', 'log', 'push'])
def test_before_init(tmp_path, cmd):
    r = Station(tmp_path, 'a').gittw(cmd)
    assert r.returncode == 1 and 'gittw init' in r.stderr and 'fatal' not in r.stderr


def test_init_without_a_name_changes_nothing(tmp_path):
    a = Station(tmp_path, 'a', identity=False)
    (a.home / '.gitconfig').write_text('[user]\nuseConfigOnly = true\n')
    r = a.gittw('init')
    assert r.returncode == 1 and 'git config --global user.name' in r.stderr
    assert not (a.task / '.git').exists()
    a.identify()
    assert a.gittw('init').returncode == 0


def test_the_quick_start(tmp_path, remote):
    a = Station(tmp_path, 'a')
    assert a.gittw('init', remote).returncode == 0
    for _ in range(2):
        r = a.gittw('sync')
        assert r.returncode == 0 and 'Sync complete.' in r.stdout, r.stdout + r.stderr
    assert a.git('rev-parse', 'HEAD') == a.git('rev-parse', '@{u}')


def test_no_remote_yet(tmp_path):
    a = Station(tmp_path, 'a')
    a.gittw('init')
    r = a.gittw('sync')
    assert r.returncode == 1 and 'gittw remote add origin' in r.stderr


def test_a_remote_with_other_tasks_is_left_alone(tmp_path, remote):
    a, b = Station(tmp_path, 'a'), Station(tmp_path, 'b')
    a.gittw('init', remote)
    a.gittw('sync')
    before = a.git('ls-remote', 'origin')
    (b.task / 'pending.data').write_text('[description:"b" uuid:"00000000-0000-0000-0000-00000000000b"]\n')
    b.gittw('init', remote)
    for cmd in ('sync', 'push', 'pull'):
        r = b.gittw(cmd)
        assert r.returncode == 1 and 'has something in it already' in r.stderr, r.stdout + r.stderr
    assert a.git('ls-remote', 'origin') == before
    assert 'uuid' in (b.task / 'pending.data').read_text()


def test_a_remote_that_has_this_history_is_followed(tmp_path, remote):
    a = Station(tmp_path, 'a')
    a.gittw('init', remote)
    a.git('push', 'origin', 'HEAD')             # by hand, without -u
    r = a.gittw('sync')
    assert r.returncode == 0 and 'Sync complete.' in r.stdout, r.stdout + r.stderr


def test_an_unreachable_remote(tmp_path):
    a = Station(tmp_path, 'a')
    a.gittw('init', str(tmp_path / 'nowhere.git'))
    r = a.gittw('sync')
    assert r.returncode == 1 and "can't reach" in r.stderr
