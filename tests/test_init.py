"""`gittw init`: a fresh repo, and adopting one. Never touches ~/.task."""
import os
import subprocess
import sys
from pathlib import Path

GITTW = Path(__file__).resolve().parent.parent / 'gittw.py'


def run(tmp_path, *args, stdin=''):
    home = tmp_path / 'home'
    home.mkdir(exist_ok=True)
    (home / 'gitconfig').write_text('[user]\nname = x\nemail = x@example.com\n')
    env = dict(os.environ, HOME=str(home), TW_TASK_DIR=str(tmp_path / 'task'), GIT_CONFIG_GLOBAL=str(home / 'gitconfig'),
               GIT_CONFIG_NOSYSTEM='1')
    return subprocess.run([sys.executable, str(GITTW), *args], capture_output=True, text=True, env=env, input=stdin)


def test_a_fresh_repo_keeps_local_rc_out(tmp_path):
    task = tmp_path / 'task'
    task.mkdir()
    (task / 'local.rc').write_text('gittw.device = here\n')
    (task / 'pending.data').write_text('')
    r = run(tmp_path, 'init')
    assert r.returncode == 0, r.stdout + r.stderr
    tracked = subprocess.run(['git', '-C', str(task), 'ls-files'], capture_output=True, text=True).stdout.split()
    assert 'pending.data' in tracked and 'local.rc' not in tracked
    assert 'local.rc' in (task / '.gitignore').read_text().split('\n')


def test_adopting_a_repo_whose_gitignore_lacks_local_rc_says_so(tmp_path):
    task = tmp_path / 'task'
    task.mkdir()
    subprocess.run(['git', 'init', '-q', str(task)], check=True)
    (task / '.gitignore').write_text('undo.data\n')
    out = run(tmp_path, 'init', stdin='n\n').stdout
    assert "doesn't list local.rc" in out
    (task / '.gitignore').write_text('undo.data\nlocal.rc\n')
    assert "doesn't list local.rc" not in run(tmp_path, 'init', stdin='n\n').stdout
