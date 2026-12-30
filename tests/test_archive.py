"""`gittw archive`: ~/.task as a folder on a USB key, and the restore.sh in it. Real `task`, git, tar and bash,
between throwaway homes. Never touches ~/.task, a mounted drive or the network."""
import json
import os
import re
import shutil
import subprocess
import sys

import pytest

from test_group_sync import Station, gittw, pytestmark  # noqa: F401


@pytest.fixture
def a(tmp_path):
    s = Station(tmp_path, 'djp', 'yoga')
    s.task('add', 'paint the "shed" \U0001f3a8')
    s.task('add', 'done already')
    s.task('done', '2')
    (s.path / 'config').mkdir()
    (s.path / '.gitignore').write_text('local.rc\nundo.data\nbacklog.data\nconfig/geo.rc\nconfig/api.creds\nlogs/\n')
    (s.path / 'config' / 'geo.rc').write_text('geo.home=here\n')
    (s.path / 'config' / 'api.creds').write_text('hunter2\n')
    (s.path / '.taskrc').write_text('verbose=nothing\n')
    (s.path / 'hooks').mkdir()
    hook = s.path / 'hooks' / 'on-exit_x.sh'
    hook.write_text('#!/bin/sh\n')
    hook.chmod(0o755)
    (s.path / 'link').symlink_to('config')
    s.key = tmp_path / 'my key'                        # a drive's name can have a space
    s.key.mkdir()
    return s


def archive(s, *args, ok=True):
    r = s.gittw('archive', str(s.key), *args, ok=ok)
    return r.stdout + r.stderr


def made(s):
    return sorted((s.key / 'tw-archives' / 'tasks').iterdir())


def restore(tmp_path, folder, name='new'):
    home = tmp_path / name
    home.mkdir(exist_ok=True)
    env = {'PATH': os.environ['PATH'], 'HOME': str(home), 'GIT_CONFIG_NOSYSTEM': '1'}
    r = subprocess.run(['bash', str(folder / 'restore.sh')], env=env, capture_output=True, text=True,
                       stdin=subprocess.DEVNULL)
    return home, r


def test_there_and_back(a, tmp_path):
    a.run('git', '-C', str(a.path), 'remote', 'add', 'origin', 'https://me:s3cret@example.com/t.git')
    a.run('git', '-C', str(a.path), 'remote', 'set-url', '--add', '--push', 'origin', 'git@example.com:t.git')
    assert 'Archived 2 tasks' in archive(a)
    folder, = made(a)
    assert all(re.fullmatch(r'[A-Za-z0-9._-]+', p.name) and p.is_file() and not p.is_symlink() for p in folder.iterdir())
    everything = b''.join(p.read_bytes() for p in folder.iterdir())
    assert b's3cret' not in everything and b'hunter2' not in everything
    assert len(json.loads((folder / 'tasks.json').read_text())) == 2

    home, r = restore(tmp_path, folder)
    assert r.returncode == 0, r.stdout + r.stderr
    task = home / '.task'
    for f in ('pending.data', 'completed.data', 'local.rc', 'config/geo.rc', '.taskrc'):
        assert (task / f).read_bytes() == (a.path / f).read_bytes(), f
    assert os.access(task / 'hooks' / 'on-exit_x.sh', os.X_OK) and os.readlink(task / 'link') == 'config'
    assert (home / '.taskrc').resolve() == (task / '.taskrc').resolve()
    git = lambda s, *w: subprocess.run(['git', '-C', str(s), *w], capture_output=True, text=True).stdout
    assert git(task, 'rev-parse', 'HEAD') == git(a.path, 'rev-parse', 'HEAD') and not git(task, 'status', '--porcelain')
    assert git(task, 'remote', 'get-url', 'origin').strip() == 'https://example.com/t.git'
    assert git(task, 'remote', 'get-url', '--push', 'origin').strip() == 'git@example.com:t.git'


@pytest.mark.parametrize('there', ['.task', '.taskrc'])
def test_never_over_what_is_there(a, tmp_path, there):
    archive(a)
    home = tmp_path / 'new'
    home.mkdir()
    (home / there).write_text('mine')
    _, r = restore(tmp_path, made(a)[0])
    assert r.returncode and 'already there' in r.stderr
    assert (home / there).read_text() == 'mine' and [p.name for p in home.iterdir()] == [there]


def test_a_damaged_archive_is_refused(a, tmp_path):
    archive(a)
    bundle = made(a)[0] / 'task.bundle'
    data = bytearray(bundle.read_bytes())
    data[-40] ^= 1
    bundle.write_bytes(data)
    home, r = restore(tmp_path, made(a)[0])
    assert r.returncode and 'damaged' in r.stderr and not list(home.iterdir())


def test_only_when_something_changed(a):
    archive(a)
    assert 'Nothing has changed' in archive(a) and len(made(a)) == 1
    a.task('add', 'one more')
    assert 'Archived 3 tasks' in archive(a)
    (a.path / 'config' / 'geo.rc').write_text('geo.home=there\n')      # gittw doesn't sync it, the archive has it
    assert 'Archived' in archive(a) and 'Archived' in archive(a, '--force')


def test_with_other_folders(a, tmp_path):
    notes, plain = a.home / 'notes', a.home / 'papers'
    notes.mkdir(), plain.mkdir()
    (notes / 'one.md').write_text('one\n')
    a.run('git', 'init', '-q', '-b', 'main', str(notes))
    a.run('git', '-C', str(notes), 'add', '-A')
    a.run('git', '-C', str(notes), 'commit', '-qm', 'one')
    (notes / 'one.md').write_text('edited\n')
    (notes / 'two.md').write_text('new\n')
    (plain / 'p.txt').write_text('p\n')
    (a.path / 'config' / 'gittw.rc').write_text('gittw.archive_with = ~/notes, ~/papers, ~/gone\n')
    assert '~/gone (gittw.archive_with)' in archive(a)
    (notes / 'two.md').write_text('newer\n')
    assert 'Archived' in archive(a)
    home, r = restore(tmp_path, made(a)[-1])
    assert r.returncode == 0, r.stdout + r.stderr
    assert (home / 'notes/one.md').read_text() == 'edited\n' and (home / 'notes/two.md').read_text() == 'newer\n'
    assert (home / 'papers/p.txt').read_text() == 'p\n'


def test_merges_into_a_station_that_went_on(a, tmp_path):
    archive(a)
    home, _ = restore(tmp_path, made(a)[0])
    a.task('add', 'only on the key')
    archive(a, '--force')
    env = dict(a.env, HOME=str(home), TW_TASK_DIR=str(home / '.task'),
               TASKRC=str(a.home / 'taskrc'), TASKDATA=str(home / '.task'))
    run = lambda *w: subprocess.run(w, env=env, capture_output=True, text=True)
    run('task', f'rc.data.location={home}/.task', 'add', 'only here')
    run(sys.executable, str(gittw.__file__), 'setup')
    run('git', '-C', str(home / '.task'), 'add', '-A')
    run('git', '-C', str(home / '.task'), 'commit', '-qm', 'here')
    r = run('git', '-C', str(home / '.task'), 'pull', '--no-rebase', '--no-edit', str(made(a)[-1] / 'task.bundle'), 'main')
    assert r.returncode == 0, r.stdout + r.stderr
    data = (home / '.task/pending.data').read_text()
    assert 'only here' in data and 'only on the key' in data


def test_where(a, tmp_path, monkeypatch):
    r = a.gittw('archive', str(tmp_path / 'nowhere'), ok=False)
    assert r.returncode and 'Is the drive mounted' in r.stderr and not (tmp_path / 'nowhere').exists()
    r = a.gittw('archive', str(a.path / 'config'), ok=False)
    assert r.returncode and 'could be pushed' in r.stderr
    x, y = tmp_path / 'x', tmp_path / 'y'
    (x / 'tw-archives').mkdir(parents=True), y.mkdir()
    monkeypatch.setattr(gittw, '_drives', lambda: [x, y])
    assert gittw.archive_places(None) == [x / 'tw-archives']
    monkeypatch.setattr(gittw, '_drives', lambda: [y])
    with pytest.raises(gittw.ArchiveError, match='The first time'):
        gittw.archive_places(None)


def test_which_are_kept():
    names = [f'2026-{m:02}-{d:02}_120000_yoga' for m in (11, 12) for d in range(1, 31)]
    names.insert(-1, '2026-12-30_080000_yoga')
    gone = gittw.archives_to_drop(names)
    kept = [n[5:10] for n in names if n not in gone]
    assert kept == ['12-13', '12-20', '12-24', '12-25', '12-26', '12-27', '12-28', '12-29', '12-30']
    assert '2026-12-30_080000_yoga' in gone and gittw.archives_to_drop(names[:1]) == []


def test_removes_only_its_own(a):
    archive(a)
    tasks = a.key / 'tw-archives' / 'tasks'
    old = made(a)[0]
    for d in range(1, 29):
        shutil.copytree(old, tasks / f'2020-01-{d:02}_120000_yoga')
    others = [tasks / '2020-01-01_120000_s5', tasks / 'my own folder']
    shutil.copytree(old, others[0]), others[1].mkdir()
    (tasks / 'partial_2020-01-01_120000_yoga').mkdir()
    assert 'Removed' in archive(a, '--force')
    assert all(p.exists() for p in others) and not list(tasks.glob('partial_*'))
    assert len(list(tasks.glob('*_yoga'))) < 12


def test_a_failure_leaves_nothing_half_made(a, monkeypatch, capsys):
    for k in ('TASKRC', 'HOME', 'TW_TASK_DIR', 'GIT_CONFIG_GLOBAL', 'GIT_CONFIG_NOSYSTEM'):
        monkeypatch.setenv(k, a.env[k])
    def full(src, dst):
        raise OSError(28, 'No space left on device')
    monkeypatch.setattr(gittw, '_copy_to_drive', full)
    args = type('A', (), dict(folder=str(a.key), encrypt=False, encrypt_to=None, force=False))
    assert gittw.cmd_archive(args) == 1 and 'No space left' in capsys.readouterr().err
    assert made(a) == []


@pytest.mark.skipif(not shutil.which('gpg'), reason='needs gpg')
def test_encrypted(a, tmp_path):
    a.env['GNUPGHOME'] = str(tmp_path / 'g')
    (tmp_path / 'g').mkdir(mode=0o700)
    r = a.run('gpg', '--batch', '--passphrase', '', '--quick-generate-key', 'me@example.com')
    assert r.returncode == 0, r.stderr
    archive(a, '--encrypt-to', 'me@example.com')
    folder, = made(a)
    assert sorted(p.name for p in folder.iterdir()) == ['RESTORE.md', 'archive.tar.gpg', 'state']
    assert b'shed' not in b''.join(p.read_bytes() for p in folder.iterdir())
    out = tmp_path / 'open'
    out.mkdir()
    r = subprocess.run(f'gpg --batch -d "{folder}/archive.tar.gpg" | tar -x -C "{out}"', shell=True, env=a.env,
                       capture_output=True, text=True)
    home, r = restore(tmp_path, out)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (home / '.task/pending.data').read_bytes() == (a.path / 'pending.data').read_bytes()
    a.run('gpgconf', '--kill', 'gpg-agent')
