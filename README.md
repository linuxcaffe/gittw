- Project: https://github.com/linuxcaffe/gittw
- Issues:  https://github.com/linuxcaffe/gittw/issues

# gittw

[![tests](https://raw.githubusercontent.com/linuxcaffe/gittw/badges/tests-main.svg)](https://github.com/linuxcaffe/gittw/actions/workflows/tests.yml)

**A Taskserver syncs your tasks. gittw syncs your whole Taskwarrior.**

Your tasks are only half of it. The other half is what you've built around them: reports, contexts, UDAs, urgency,
hooks, scripts, themes. A Taskserver carries none of that, so a second device gets your data and a bare
Taskwarrior. gittw syncs the **entire `~/.task` directory**, so every device has the same working environment:

| Travels between your devices | Taskserver | gittw |
|---|---|---|
| Tasks, pending and completed | yes | yes |
| `.taskrc`: reports, contexts, urgency, UDA definitions | no | yes (kept in `~/.task`, [see below](#sync-your-own-stations)) |
| Hooks | no | yes |
| Scripts, config files, themes, docs | no | yes |
| Apps installed with `tw -I` | no | yes |
| Who changed what, when, on which device | no | yes, in git |

It matters because tasks depend on their environment. Without its UDA definitions, a task's own fields are
orphans; without your hooks, whatever they do for you stops; without your reports, `task next` is someone else's.

**Install once, have it everywhere.** With [awesome-taskwarrior](https://github.com/linuxcaffe/awesome-taskwarrior),
`tw -I some-hook` on the laptop and a `gittw sync` on each side puts that hook on the phone too, configured the same
way. A new device is a `git clone` away from being yours ([A new station](#a-new-station)). What should differ per
device stays in its own `local.rc`, which never travels.

**Already have a Taskserver?** Nothing changes until you say so. On Taskwarrior 2.6, `task sync` goes on using the
Taskserver and `gittw sync` uses git. In Taskwarrior 2.7 (in development), `task sync` does either: the Taskserver if
`taskd.server` is set, otherwise gittw. `sync.method=gittw` or `sync.method=taskd` in your `.taskrc` chooses one, and
`task diag` shows which is in use. It's one or the other for a set of devices: `gittw sync` never contacts a
Taskserver, and syncing the same tasks both ways leads to trouble.

## What it does

gittw keeps Taskwarrior 2.6's `~/.task` in a git repo on a host you pick. It does three things:

- **Sync** your own devices (*stations*): a laptop, a desktop, a phone. Each one works offline, and `gittw sync`
  brings them together, tasks and environment. Two stations that changed the same task are merged field by field,
  so nothing is lost.
- **Share** some tasks with other people and keep the rest private: only those tasks travel, never your
  environment. Put a task in `group:dev` and it travels through that group's own small repo; `user:sam` says whose
  it is. `gittw claim` takes one, `gittw handback` gives it back for review, and reports show who has what.
- **See** what happened: `gittw history` for any task or filter, from every station and person, `gittw news` for
  what others did since you last looked, `gittw status` for what's waiting.

No TaskServer, no hosted service: a git remote you control, and the tools you already have. Shared tasks use
plain Taskwarrior attributes (`group:`, `user:`, `state:`, `start`), so every report, filter and client already
understands them: in [tw-web](https://github.com/linuxcaffe/tw-web)'s Kanban, a claimed task is in the Started
lane and a handed-back one in Review.

**Contents:** [What it does](#what-it-does) · [Quick start](#quick-start) · [Sync](#sync-your-own-stations) ·
[Share](#share-tasks-with-other-people) · [See](#see-what-happened) · [Commands](#commands) ·
[Settings](#settings) · [How it works](#how-it-works) · [Setting up](#setting-up) · [Changes](#changes)

## Quick start

```bash
tw -I gittw                                   # with awesome-taskwarrior (see Setting up for other ways)
gittw init git@github.com:you/tasks.git       # ~/.task becomes a repo, with that remote (a private one!)
gittw sync                                    # commit, pull, push: run it whenever you like
```

On your next device, clone the same repo as `~/.task`, and your tasks, config, hooks and scripts arrive together
([A new station](#a-new-station) has the steps). Each `task` command is committed by a hook as you go; `sync` is what
moves it between stations.

To share, someone starts a group in an empty private repo, everyone else joins, and you say who you are:

```bash
gittw group create dev git@github.com:you/dev-tasks.git    # once, by whoever starts it
gittw group join dev git@github.com:you/dev-tasks.git      # everyone else
echo 'gittw.user = sam' >> ~/.task/local.rc                # your name, on each of your stations
task 42 modify group:dev                                   # share a task; gittw sync sends it
```

## Sync your own stations

A **station** is a device with a clone of `~/.task`, named by `gittw.device` in its own `~/.task/local.rc` (kept
out of git; else the hostname). Work on any of them, online or not, and sync when you can.

```bash
gittw sync        # commit what's changed, pull (rebase), push: the everyday command
gittw status      # what's uncommitted, what's incoming and from which station, when each one last synced
```

- **Nothing to merge by hand.** Two stations that each added tasks, or changed different tasks, never conflict.
  One task changed on both: each field takes the side that changed it; a field both changed takes the later one.
  Tags, dependencies and annotations merge entry by entry. A task finished on one station stays finished, even
  if the other edited it later (the edit is kept).
- **Auto-commit:** a hook commits after every `task` command that changes something, so every change is in
  git, with its station and time. `gittw.autocommit = no` turns it off.
- **Stable IDs:** with `gc=off` in your `.taskrc`, IDs don't move under you; `sync` runs Taskwarrior's gc once,
  right after pulling.
- **Safe to interrupt:** a sync that's cut off (a closed terminal, a dropped network) undoes its pull, and a
  dropped connection is tried again. A conflict gittw can't merge (another file both sides changed) undoes the
  pull and names the file.
- **Safe to work during:** tasks you change while a sync runs are kept, and go out with it or with the next one.
- **Clock check:** where two stations change the same field the later time wins, so `sync` warns when this
  station's clock is more than a minute off.
- **Undo:** `gittw undo` lists recent commits and restores `~/.task` to one of them, as a new commit: nothing
  is rewritten, so the undo can be undone.

**Let your `.taskrc` travel too.** Taskwarrior keeps it in your home directory, outside `~/.task`, so `gittw init`
offers to move it in and leave a symlink. Say yes: it's where your reports, contexts and UDAs are defined.

**What doesn't travel** is whatever lives outside `~/.task`: Taskwarrior itself, compiled programs, Python packages a
hook needs. Install those on each station.

## Share tasks with other people

A **group** is a small private git repo that holds only that group's tasks, never your `~/.task`. Everyone in it
has their own stations and their own private tasks; only the group's tasks go through the group's repo.

### Putting tasks in a group

`group:` says who a task is shared with (one group, or none: private). By hand, or by rule in
`config/gittw.rc`:

```bash
task 42 modify group:dev
```

```ini
group.dev.auto = project:tw, project:nb, +dev
```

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

### Who does what

`user:` says whose a task is. `state:` says where it is in its work. Two commands do the usual steps in one go:

```bash
gittw claim 42                                  # take it and start it
gittw handback 42 "Fixed in abc1234"            # done: give it back to whoever added it, for review
```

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

| Report | Shows |
|---|---|
| `task share` | everything shared, by group: who has it, then project |
| `task mine` | shared and yours (`gittw.user`) |
| `task others` | shared and someone else's |
| `task unclaimed` | shared, with no `user:` yet |
| `task review` | waiting for review (`state:review`, or the `+review` tag used before 0.12.0) |

Each of them shows a short UUID beside the ID. IDs are numbered per station, so two people's `12` are different
tasks; the short UUID is the same everywhere. Quote that one to the others: `claim`, `handback` and `history` take
it too.

### Syncing a group

```bash
gittw group create dev git@github.com:you/dev-tasks.git   # whoever starts it, with an empty private repo
gittw group join dev git@github.com:you/dev-tasks.git     # everyone else, once the git host lets them in
gittw sync                                                # your own stations, then each group
gittw group                                               # your groups, and who synced when
gittw group check                                         # shared tasks that need attention
gittw group leave dev                                     # stop on this station; the tasks stay
```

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

Worth knowing:

- **Names are labels, not logins.** Whoever can push to the group's repo can change any task in it, under any
  name: the git host decides who that is. Commits carry your `gittw.user` and station, never your email address.
- **Taking a task out doesn't erase it:** the group repo's git history keeps what was sent.
- No hook runs on tasks that arrive from a group.
- A hook that allows one active task at a time (`stop-started`) stops the others' too: don't use it with groups.
- A station can be in groups without a repo of its own anywhere else: `gittw init`, then `join`.

## See what happened

**One task's whole story**, from every station and person, as far back as the repo goes (`task info` only knows
this station's changes):

```
$ gittw history 12
ce3d578d  fix the gutter
2026-12-01 17:30  djp on yoga  added "fix the gutter"
2026-12-02 09:12  sam on s5    due 2026-12-20; +roof
2026-12-19 22:14  djp on yoga  completed
```

**Recent changes** to any task, or to the tasks a filter matches now (finished ones too; the context is
ignored, and nothing typed there can change a task):

```
$ gittw history project:home
2026-12-19 17:30  djp on yoga  ce3d578d  fix the gutter   due 2026-12-20; +roof
2026-12-19 18:02  sam on s5    41f0a9c2  buy shingles     completed
```

`-n 50` shows more; `--by sam` (or `--by s5`) only what that person or station did. A purge of many tasks is one
line.

**News**: what others changed since you last looked, your own tasks first. Looking marks it read, on this station;
`--peek` doesn't.

```
$ gittw news
2 tasks changed by others since 2026-12-20 09:12 (* yours):
* 029c63c8  fix the gutter
      12-20 13:40  sam on s5: started; annotated "needs a longer ladder"
  e8eb451d  buy shingles
      12-20 13:52  sam on s5: completed
```

"Others" goes by `gittw.user`: what you did on another station isn't news, as long as that station has your name
too. `history`, `news`, `status`, `group check` and `unshared` all take `--json`, for clients such as tw-web.

## Commands

```bash
gittw sync                          # commit, pull, push; then each group (the everyday command)
gittw status [--fetch] [--json]     # what's uncommitted, incoming by station, when stations last synced
gittw pull | push                   # commit, then only pull (rebase) or only push
gittw undo [--to N|HASH]            # restore ~/.task to an earlier commit, as a new commit

gittw claim TASK [--no-start]       # take a shared task (TASK: an ID, a UUID or its first 8 characters)
gittw handback TASK ["note"] [--to NAME]   # give it back for review
gittw group                         # your groups; create, join, check, leave
gittw unshared                      # open tasks a group rule matches and no group has

gittw history [-n N] [--by NAME] [TASK | FILTER]   # what changed, when, and who did it
gittw news [--peek]                 # what others changed since you last looked
gittw log [-n N]                    # recent commits, and who made each

gittw init [REMOTE]                 # make ~/.task a repo (new, or an existing one: it shows what it found and asks)
gittw setup                         # configure this clone's merge driver (sync does it too)
gittw remote add|set-url|show       # manage the remote
```

`gittw COMMAND --help` says more. gittw works on `TW_TASK_DIR` when it's set, otherwise `~/.task`.

## Settings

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

`config/share.rc` defines the `group`, `user` and `state` attributes and the reports above; it's included from
`included.rc`. The hook reads `gittw.rc` directly (calling `task` from a hook would be slow); each commit costs
about 30 ms. To take the hook out of the chain, use [hook-ctrl](https://github.com/linuxcaffe/tw-hook-ctrl).

## How it works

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
one step, holding git's lock so that no hook commits halfway. If a task changed meanwhile, that change is committed and merged first. Up to 0.13.2 `git pull` worked on
the live files, and an edit made during a slow download could be lost.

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

**Tested where tasks could get lost.** The tests run real `task` and real git between throwaway stations: two that edit
the same task, tasks changed in the middle of a sync, a pull that's interrupted, random runs of edits and syncs. Every
push runs all of them on GitHub, against the released Taskwarrior 2 and on the oldest and newest Python gittw is
tested with (3.10 and 3.14), and a skipped test counts as a failure. To run them yourself: `python3 -m pytest tests`.

## Setting up

### With awesome-taskwarrior

```bash
tw -I gittw
```

Installs `gittw` to `~/.task/scripts/`, its hooks to `~/.task/hooks/` (`on-exit_gittw.py` commits;
`on-add_zz-gittw.py` applies group rules and does nothing until you write one), and `config/gittw.rc` and
`config/share.rc`. `tw -u gittw` updates it. A config file that differs from the new one is kept, with the new
one beside it as `.new`: compare, and move it into place.

### By hand

```bash
git clone https://github.com/linuxcaffe/gittw.git ~/dev/gittw
ln -s ~/dev/gittw/gittw.py ~/.local/bin/gittw
ln -s ~/dev/gittw/on-exit_gittw.py ~/.task/hooks/on-exit_gittw.py      # commits after each task command
ln -s ~/dev/gittw/on-add_zz-gittw.py ~/.task/hooks/on-add_zz-gittw.py   # group rules
cp ~/dev/gittw/share.rc ~/.task/config/ && echo 'include ~/.task/config/share.rc' >> ~/.taskrc
```

### A new station

```bash
mv ~/.task ~/.task.before                          # only if there is one already (tw makes it); check it for tasks
git clone git@github.com:you/tasks.git ~/.task    # your existing tasks and config arrive at once
ln -s ~/.task/.taskrc ~/.taskrc                    # if you keep .taskrc in ~/.task
echo 'gittw.device = laptop' >> ~/.task/local.rc   # and gittw.user, if you share
gittw sync
```

`local.rc` is per station, and `gittw init` keeps it out of git (0.13.1; on a repo set up earlier, check that
`.gitignore` lists it: `init` says so when it doesn't). An Android phone runs
gittw in Termux; [tw-mobilize](https://github.com/linuxcaffe/tw-mobilize) sets one up (Taskwarrior 2.6, the
clone, `local.rc`, tw-web).

### What to keep out of git

`gittw init` writes a `.gitignore` for Taskwarrior's runtime files (`undo.data`, `backlog.data`, locks, logs) and
`local.rc`.
Everything else travels, `hooks/` and `scripts/` included: that's the point. awesome-taskwarrior's manifest records
`~/.task/…` paths, so its apps work wherever they land. If a hook or script only makes sense on one machine, add
that file to `.gitignore` rather than its whole directory.

Hooks and scripts are code that runs on every station, so keep the repo private and give push access to nobody
but yourself. Sharing with others goes through a [group](#share-tasks-with-other-people), which carries tasks only.

### Credentials: git-crypt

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

### Other clients

- [tw-web](https://github.com/linuxcaffe/tw-web) syncs with gittw on its own and from its Sync button, shows
  history, and its Kanban lanes are the `state` field claim and handback set.
- [awesome-taskwarrior](https://github.com/linuxcaffe/awesome-taskwarrior)'s `tw sync` runs `gittw sync` once the
  shim is registered: `cp tw-sync.sh ~/.task/scripts/tw-sync`, then add
  `sync|tw-sync|Git-based sync (gittw)|command` to `~/.task/config/.tw_wrappers`.

## Changes

| Version | |
|---|---|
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

## About

- License: MIT
- Requires: Git, Python 3.10+, Taskwarrior 2.6
- Runs on: Linux, Android (Termux)
- Version: 0.15.0
