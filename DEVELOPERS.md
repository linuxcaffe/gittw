# gittw for developers

How gittw works inside, and what you need to change it, package it or write a client for it. To use it, read
[README.md](https://github.com/linuxcaffe/gittw#readme).

**Contents:** [The files](#the-files) · [How it works](#how-it-works) · [Groups](#groups-in-detail) ·
[Archives](#archives) · [Settings in full](#settings-in-full) · [Installing by hand](#installing-by-hand) ·
[Credentials](#credentials-git-crypt) · [Clients](#clients) · [Tests](#tests) · [Releasing](#releasing) ·
[Changes](#changes)

## The files

| File | Goes to | |
|---|---|---|
| `gittw.py` | `~/.task/scripts/gittw` | everything: the commands, the merge driver, groups, history |
| `on-exit_gittw.py` | `~/.task/hooks/` | commits after each `task` command that changed something |
| `on-add_zz-gittw.py` | `~/.task/hooks/` | applies the group rules; does nothing until there is one |
| `gittw.rc` | `~/.task/config/` | settings; gittw and its hooks read it directly, task doesn't |
| `share.rc` | `~/.task/config/` | `group`, `user`, `state` and the share reports; task reads it |
| `tw-sync.sh` | (by hand) | a `tw sync` keyword, see [Clients](#clients) |

What it keeps, all of it one station's own:

| In `~/.task` | |
|---|---|
| `.git/gittw-merge.log` | each decision of the merge driver |
| `.git/gittw-pull` | the folder a pull merges in, removed afterwards |
| `.git/gittw-history.json` | what `history` has read so far; safe to delete |
| `.git/gittw-groups/NAME` | the clone of a group's repo |
| `.git/gittw-kept/` | an untracked file that gave way to a shared one |

`.stations/<name>` is tracked, and so is `.gitattributes`, which names the merge drivers. gittw works on `TW_TASK_DIR` when
it's set, otherwise `~/.task`.

## How it works

**The first run.** Before a command that needs them, gittw checks for git, a repo, and (for `init`) a git name and email,
and says what to type; `group` and `unshared` work without a repo, and `--json` answers its reader instead. A branch with
no upstream is dealt with at the first sync, pull or push: an empty `origin` gets everything, one with this history is
followed, and one with any other content is refused. Two unrelated histories are never merged by guess.

**The hook commits, sync moves.** Each commit costs about 30 ms and is local. With `gc=off` in `.taskrc`, IDs don't move:
`sync` runs Taskwarrior's gc once, right after pulling. A station's clock matters where both sides changed one field, so
`sync` compares it with the git host's and warns above a minute.

**Merging by task.** Taskwarrior keeps one task per line, and git merges by line, so two stations that each added
a task would conflict. `gittw merge-data` is a git merge driver for `pending.data` and `completed.data` (named in
the tracked `.gitattributes`, set up per clone by `gittw setup` or the first sync). It merges three ways, task
by task, by UUID:

- a task only one side changed takes that change; new tasks from both sides are kept;
- a task both sides changed is merged field by field. Fields that only make sense together (`status` and `end`,
  the recurrence fields, the dates `edate` comes from) come from one side. With no common ancestor, or a line it
  can't read, the later copy wins whole;
- a task line may be Taskwarrior's `[…]` (FF4) or a JSON line (`data.format=json`, planned for Taskwarrior 2.7), and
  the two mix: they merge field by field all the same, and the result is JSON if either side's line was. Going from
  one to the other isn't a change. Every station needs gittw 0.14.0 **before** any of them writes JSON lines: older ones
  drop those tasks when both sides changed the file;
- a line with no UUID stops the merge, with nothing changed, and says which line it is;
- removed on one side and changed on the other: the change is kept;
- this side's order first, then the other side's new tasks, so IDs here stay put.

Each decision goes to `.git/gittw-merge.log`. After the pull, `sync` does the same for a task the two sides hold in
different files (finished on one, edited on the other), drops a task left in both files (keeping the newer copy),
and reports a recurring template that ended up with two pending instances: which to keep is yours to decide.

**A pull leaves your files alone until the last moment.** It fetches, merges in a folder of its own
(`.git/gittw-pull`), waits for a running `task` to finish (10 seconds at most), and then puts the result in place in
one step, holding git's lock so that no hook commits halfway. If a task changed meanwhile, that change is committed and
merged first. Up to 0.13.2 `git pull` worked on the live files, and an edit made during a slow download could be lost.

**Pulls that can't finish are undone.** A conflict gittw can't merge (a file other than the task data that both
sides changed), or a hangup, terminate or interrupt during the pull, removes that folder: your files and
commits are as they were, and the error names what conflicted. A sync refuses to start while a rebase is
stopped, and says how to finish or undo it. A SIGKILL can't be caught: a caller's timeout should send SIGTERM
first. A pull or push that fails with a dropped connection is tried twice more, after 3 and 10 seconds.

**Two push URLs.** With a main remote and a mirror on `origin` (say Codeberg and GitHub), gittw pushes to the one
`origin` fetches from first, and to the mirror only once that worked. Nothing reads the mirror, so its push is
forced, and a mirror left out of step is put right at the next sync.

**Files from other tools.** awesome-taskwarrior's `config/.tw_manifest` merges as a union (each install only adds
lines), so two stations installing the same app don't conflict. tw-events' `my-events.txt` merges as a union too;
the files it generates take either side, and `sync` rebuilds them after a pull.

**Who and where.** Every commit ends with `Station: s5` and, with `gittw.user`, `User: sam`. History reads those,
from the commits that changed the task data, not from Taskwarrior's `undo.data` (which isn't shared). What it has
read is kept in `.git/gittw-history.json` (this station's own, safe to delete), so only newer commits are read
each time. Every sync writes `.stations/<name>` with the time, so the others know when it last synced.

**Groups.** Each group is a clone in `~/.task/.git/gittw-groups/NAME`. `sync` fetches it, merges the group's
tasks with yours three ways (from where this station last synced), field by field, commits and pushes the result,
and writes it back into your data, keeping your own fields. A push that loses a race with someone else's is done
again.
A commit to the group carries the station and user of who made the change, so `history` names them and not the
station that relayed it.

**With a Taskserver.** Nothing changes until you say so. On Taskwarrior 2.6, `task sync` goes on using the
Taskserver and `gittw sync` uses git. In Taskwarrior 2.7 (in development), `task sync` does either: the Taskserver if
`taskd.server` is set, otherwise gittw. `sync.method=gittw` or `sync.method=taskd` in your `.taskrc` chooses one, and
`task diag` shows which is in use. It's one or the other for a set of devices: `gittw sync` never contacts a
Taskserver, and syncing the same tasks both ways leads to trouble.

## Groups in detail

### Rules

| Rule term | Matches |
|---|---|
| `project:tw` | `tw` and `tw.web`, but not `tw2nb` or `tw-web` (Taskwarrior's own `project:tw` matches those too) |
| `project.is:tw` | `tw` alone |
| `project.has:web` | a project with `web` anywhere in its name |
| `+dev` | a tag |
| `desc.has:gittw` | the description contains it, in any case |

A rule applies once, when a task is added, and says so: `gittw: group:dev (project:tw)`. The first group that
matches wins, a group you type wins over any rule, and `+private` keeps a task out. Modifying a task never
shares it, so renaming a project can't: `gittw unshared` lists open tasks a rule matches that no group has.

### Claim and handback

**`gittw claim`** syncs first, to see who has the task now, and refuses one that's someone else's. Then it sets
`user:` to you, starts the task and sets `state:started`, and syncs again. If someone claimed it in between and
their change came later, it's theirs, and `claim` tells you. `--no-start` only takes it; `--no-sync` skips the
syncs.

**`gittw handback`** annotates your note, stops the task, sets `user:` to whoever added it (gittw knows from the
history; `--to NAME` for someone else) and `state:review`, then syncs. The task stays open: they look at it, then
finish it or send it back.

A shared task's life, and where it is on a Kanban board:

| Step | Done by | The task | tw-web Kanban lane |
|---|---|---|---|
| Added | anyone, or a rule | `group:dev`, no `user:` | (none yet) |
| Claimed | `gittw claim` | `user:sam`, started, `state:started` | Started |
| Handed back | `gittw handback` | `user:djp`, stopped, `state:review`, a note | Review |
| Finished | `task done` | completed | Done |

`state` is the field tw-web's Kanban lanes use; gittw defines it itself, so nothing here needs tw-web. Moving a
card in Kanban changes the same fields, and everyone in the group sees the same lane. A `user:` filter (`task
user:sam`) shows one person's tasks.

### What a sync sends

`create` and `join` list the tasks they'd send and ask first (`--yes` doesn't). After that, every open task you
put in the group goes at the next sync, and `sync` says how many were newly shared.

| | |
|---|---|
| What travels | description, status, project, tags, priority, annotations, `user`, `state`, start, due, scheduled, until, and dependencies on tasks also in the group |
| What stays yours | `wait`, every other attribute, and dependencies on private tasks. Others' changes never overwrite them |
| What's never sent | tasks tagged `+private`, and recurring templates (their instances go, as plain tasks) |
| Two people change one task | merged field by field, as between your own stations |
| You take a task out (`modify group:`) | it stays yours; the others' copy becomes a deleted task, so nothing they added is lost |
| A task vanishes here (an old backup) | it comes back from the group: only `group:` or `+private` takes one out |

**`gittw group check`** lists shared tasks that need someone's attention, and what to do about each: one that
waits for a private task of yours (the others can't see what it waits for), one for a `user:` nobody in the group
goes by, and one claimed but untouched for more than 7 days (`--days N`; a task you've put off with `wait` or a
future `scheduled` isn't listed). It changes nothing.

No hook runs on tasks that arrive from a group. A station can be in groups without a repo of its own anywhere else: `gittw
init`, then `join`.

## Archives

`gittw archive` writes `tw-archives/tasks/DATE_TIME_STATION/` on a drive:

| | |
|---|---|
| `task.bundle` | `git bundle` of `~/.task`, all branches and tags; unpacked once as a check before it's copied |
| `task.gitconfig` | its remotes and upstreams, without passwords or tokens in `https://` addresses |
| `station.tar` | what git ignores of `local.rc` and `config/*.rc` |
| `taskrc` | `~/.taskrc`, when it isn't a link into `~/.task` |
| `tasks.json` | `task export` |
| `with.tsv`, `NAME.*` | what `gittw.archive_with` names: a bundle and `NAME.uncommitted.tar` for a git repository, `NAME.tar` for anything else |
| `archive.txt`, `state` | what `restore.sh` checks against; a fingerprint, to skip an archive when nothing changed |
| `RESTORE.md`, `restore.sh`, `SHA256SUMS` | `restore.sh` is `RESTORE_SH` in `gittw.py` |

- Only plain files with plain names: most keys are FAT, which has no links, permissions or colons. Links and modes are
  inside the bundles and tars.
- It's written as `partial_…`, read back, then renamed; older ones are removed only after that, and only this station's.
- An uncommitted change is committed first, as a sync does.
- What `.gitignore` keeps out (other than the settings above) isn't in it, and git-crypt's files are in it encrypted,
  without the key.
- `--encrypt` (a passphrase) and `--encrypt-to KEY` (a gpg key, asks nothing) put it all in one `archive.tar.gpg`, beside
  `RESTORE.md`.

## Settings in full

In `~/.task/config/gittw.rc`, shared by all your stations; the same key in `~/.task/local.rc` (this station
only) wins:

| Setting | Default | |
|---|---|---|
| `gittw.device` | the hostname | this station's name (put it in `local.rc`) |
| `gittw.user` | (none) | your name, on commits and in groups (put it in `local.rc` on each of your stations) |
| `gittw.autocommit` | `yes` | `no`: the hook stays installed but doesn't commit |
| `gittw.gc_at_sync` | `yes` | `no`: sync doesn't run Taskwarrior's gc after pulling |
| `gittw.clock_check` | `yes` | `no`: sync doesn't compare this station's clock with the git host's |
| `group.NAME.auto` | (none) | the rule that puts new tasks in group NAME |
| `gittw.archive_with` | (none) | git repositories, files and folders `gittw archive` takes along, separated by commas |

`config/share.rc` defines the `group`, `user` and `state` attributes and the reports above; it's included through
`apps.rc` (tw 2.29.0). The hook reads `gittw.rc` directly (calling `task` from a hook would be slow); each commit costs
about 30 ms. To take the hook out of the chain, use tw-tweak's Hooks tab (`tw hooks`).

## Installing by hand

```bash
git clone https://github.com/linuxcaffe/gittw.git ~/dev/gittw
ln -s ~/dev/gittw/gittw.py ~/.local/bin/gittw
ln -s ~/dev/gittw/on-exit_gittw.py ~/.task/hooks/on-exit_gittw.py      # commits after each task command
ln -s ~/dev/gittw/on-add_zz-gittw.py ~/.task/hooks/on-add_zz-gittw.py   # group rules
cp ~/dev/gittw/share.rc ~/.task/config/ && echo 'include ~/.task/config/share.rc' >> ~/.taskrc
```

`tw -I gittw` installs `gittw` to `~/.task/scripts/`, its hooks to `~/.task/hooks/` (`on-exit_gittw.py` commits;
`on-add_zz-gittw.py` applies group rules and does nothing until you write one), and `config/gittw.rc` and
`config/share.rc`. `tw -u gittw` updates it. A config file that differs from the new one is kept, with the new
one beside it as `.new`: compare, and move it into place.

### What stays out of git

`gittw init` writes a `.gitignore` for Taskwarrior's runtime files (`undo.data`, `backlog.data`, locks, logs) and
`local.rc`. Everything else travels, `hooks/` and `scripts/` included: that's the point. awesome-taskwarrior's manifest records
`~/.task/…` paths, so its apps work wherever they land. If a hook or script only makes sense on one machine, add
that file to `.gitignore` rather than its whole directory. On a repo set up before 0.13.1, check that `.gitignore`
lists `local.rc`; `init` says so when it doesn't.

## Credentials: git-crypt

Some config files hold API keys or tokens. [git-crypt](https://github.com/AGWA/git-crypt) keeps them encrypted
in the repo and readable on your stations:

```bash
cd ~/.task && git-crypt init
echo '*.creds filter=git-crypt diff=git-crypt' >> .gitattributes
git add .gitattributes config/*.creds && git commit -m "git-crypt: encrypt credential files"
git-crypt export-key ~/.git-crypt-task.key       # keep it safe, outside the repo
git-crypt unlock ~/.git-crypt-task.key           # on each other station, once
```

Move the key over a secure channel (a USB stick, the local network), never through the repo or email.

## Clients

- `status`, `history`, `news`, `group check` and `unshared` take `--json`. `news --peek --json` is for a badge: it doesn't
  count as looking.
- `history` with a filter includes finished tasks and ignores the context; nothing typed there can change a task. `news`
  leaves out what `gittw.user` did on any station, so each of a person's stations needs the name.
- Stop a running `gittw sync` with SIGTERM, not SIGKILL: it undoes its pull first.
- [tw-web](https://github.com/linuxcaffe/tw-web) syncs with gittw on its own and from its Sync button, shows
  history, and its Kanban lanes are the `state` field claim and handback set.
- [awesome-taskwarrior](https://github.com/linuxcaffe/awesome-taskwarrior)'s `tw sync` runs `gittw sync` once the
  shim is registered: `cp tw-sync.sh ~/.task/scripts/tw-sync`, then add
  `sync|tw-sync|Git-based sync (gittw)|command` to `~/.task/config/.tw_wrappers`.

## Tests

**Tested where tasks could get lost.** The tests run real `task` and real git between throwaway stations: two that edit
the same task, tasks changed in the middle of a sync, a pull that's interrupted, random runs of edits and syncs. Every
push runs all of them on GitHub, against the released Taskwarrior 2 and on the oldest and newest Python gittw is
tested with (3.10 and 3.14), and a skipped test counts as a failure. To run them yourself: `python3 -m pytest tests`.

Run in parallel they take a few minutes: `ls tests/test_*.py | xargs -P 3 -n 1 python3 -m pytest -q`. On a very busy
machine a sync test can say "a task command is running"; run that file again by itself. `tests/test_first_run.py` walks
through the README's Quick start: when you change one, change the other.

## Releasing

Bump `__version__` in `gittw.py`, `version=` in `gittw.meta`, `VERSION` in `gittw.install` and the README's last line, add a
row below, then `make-awesome.py --push "message"` (awesome-taskwarrior) from this repo.

## Changes

| Version | |
|---|---|
| 0.16.0 | `gittw archive`: everything on a USB key, with a script that puts it back |
| 0.15.1 | the README is for people who use gittw; this file has the rest |
| 0.15.0 | the first `gittw sync` after `init` sends everything itself; without git, a git name and email, or a repo, gittw says what to do |
| 0.14.3 | text that isn't valid UTF-8 (an emoji garbled on its way through a hook) no longer stops a sync; it is kept as it is |
| 0.14.2 | group rules are read by code shared with need-priority (`tw_auto.py`), and know `project.has:text` |
| 0.14.1 | the README says first that the whole `~/.task` syncs, and what to do with a Taskserver |
| 0.14.0 | task data as JSON lines (`data.format=json`) merges by field, also mixed with FF4; a line with no UUID stops the merge |
| 0.13.4 | after a pull, tw-alarms sets or cancels what changed |
| 0.13.3 | tasks changed while a sync runs are no longer lost; a commit waits for the hook's own |
| 0.13.2 | the share reports show a short UUID, the same for everyone |
| 0.13.1 | `gittw init` keeps `local.rc` out of git; the README rewritten |
| 0.13.0 | `gittw claim`: take a shared task, unless it's someone else's |
| 0.12.0 | `gittw handback` and `state:review`; `state` travels in a group |
| 0.11.1 | `task share` shows the user before the project |
| 0.11.0 | `gittw group check` |
| 0.10.0 | `gittw news` |
| 0.9.0 | groups sync through their own repo |
| 0.8.0 | `group:`, `user:`, group rules, and the share reports |
| 0.7.0 | history is kept between runs; a purge is one line |
| 0.6.0 | `history` takes a filter, or nothing; `--json` |
| 0.5.0 | `gittw.user`, `gittw history`, the clock check |
| 0.4.0 | a task changed on both sides merges field by field; finished stays finished |
| 0.3.x | stations, merging by UUID, gc at sync, safe pulls, retries, mirrors, tw-events and manifest merging |
