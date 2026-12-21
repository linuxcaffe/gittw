- Project: https://github.com/linuxcaffe/gittw
- Issues:  https://github.com/linuxcaffe/gittw/issues

# gittw

Git-based sync for Taskwarrior — keep your task database backed up and in sync across machines without a TaskServer.

## TL;DR

- `gittw sync` — commit local changes, pull (rebase), push in one command
- **Several stations** (a laptop, a phone) can both change tasks between syncs: a merge driver merges
  `pending.data` and `completed.data` **by task UUID**, so two new tasks, or edits to different tasks,
  never conflict; a task changed on both sides is merged **field by field** (0.4.0)
- Every commit names its station (`Station: s5`), `gittw status` shows what's incoming from which
  station and when each one last synced; `--json` for clients (0.3.0)
- `gittw history` tells what changed, when, and who did it, from every station: recently, for one task
  (0.5.0), or for any filter (0.6.0)
- **Share some tasks with other people and keep the rest private** (0.9.0): tasks in `group:dev` sync through
  the group's own repo; `user:sam` says whose each is. By hand or by your own rules, with reports: `task share`,
  `mine`, `others`, `unclaimed`, `review` (0.8.0); `gittw news` tells what others changed since you looked (0.10.0), and `gittw claim` takes one (0.13.0) and `gittw handback` gives it back for review (0.12.0)
- `gittw sync` warns when this station's clock is clearly off (0.5.0)
- `gittw sync` runs Taskwarrior's gc once, right after pulling, so a station with `gc=off` keeps stable
  IDs and never moves tasks between files on a mere read (0.3.0)
- `gittw init` — set up an existing or new `~/.task/` as a git repo, with a sane `.gitignore`
- Detects an existing `~/.task/` git repo, shows what it found, asks before touching anything
- Auto-commit after every Taskwarrior operation via an on-exit hook
- `tw sync` routes to `gittw sync` via the awesome-taskwarrior wrapper system
- Sync button in [tw-web](https://github.com/linuxcaffe/WebTaskManager) calls `/api/sync` → `gittw sync`
- Optional `git-crypt` integration encrypts credential files transparently — safe to push to GitHub
- Respects `TW_TASK_DIR` — works with B+C dev/prod isolation
- No TaskServer required. No third-party sync service. Just git and a remote you control.
- Requires Git, Python 3.6+

## Why this exists

Taskwarrior's built-in `task sync` requires a TaskServer (or a hosted service like Inthe.AM). Setting one up is a project in itself, and hosted options have a history of going away. WingTask, a popular hosted option, shut down in 2024. If your sync relied on it, your tasks stopped syncing that day.

Git already does everything sync needs: history, conflict detection, remote hosting on infrastructure you choose. The only missing piece was a thin wrapper that knows about `~/.task/` specifically — what to track, what to ignore, and how to make the commit-pull-push cycle feel like a single operation.

`gittw` is that wrapper. It adds a `.gitignore` that excludes runtime-only files (`undo.data`, `backlog.data`, lock files), runs `pull --rebase` to keep history linear, and auto-commits after every `task` command via a hook.

## What this means for you

Every Taskwarrior operation is automatically committed. When you sit down at a second machine, `gittw sync` brings it up to date. Your task history is in git — browsable, recoverable, and stored wherever you keep your other private repos.

## Core concepts

**Stations** — each machine with a clone of `~/.task` is a station, named by `gittw.device` in its
untracked `~/.task/local.rc` (else its hostname). Sync often; when two stations did change tasks between
syncs, the merge driver sorts it out (below), and `gittw status` says what's waiting.

**Merging task data by UUID** — Taskwarrior keeps one task per line, and git merges by line, so two
stations that each added a task (both append to `pending.data`) would conflict. `gittw merge-data` is a
git merge driver for `pending.data` and `completed.data` (named in the tracked `.gitattributes`,
configured per clone by `gittw setup`, or by the first `gittw sync`). It merges three ways, task by task:

- a task only one side changed takes that change; new tasks from both sides are kept;
- a task both sides changed is merged field by field (0.4.0, below);
- removed on one side and changed on the other: the change is kept, so nothing is lost silently;
- this side's order first, then the other side's new tasks, so IDs here stay put.

**One task, changed on both sides** (0.4.0; before, the later copy won whole and the other side's changes
were dropped). You move the due date on the laptop, add a note on the phone: both are kept.

- A field only one side changed takes that change. Tags, dependencies and annotations merge entry by entry.
- A field both changed keeps the value from the side with the later `modified`.
- **Finished stays finished:** a task done or deleted on one station and edited on the other, even later, stays
  done or deleted, with the edit kept. (Before, a later edit brought it back.) If both changed its status, the
  later side wins.
- Fields that only make sense together come from one side when both changed them: `status` and `end`; the
  recurrence fields (`r`, `type`, `ranchor`, …); the dates `edate` is computed from.
- With no common ancestor, or a line gittw can't parse, the later copy wins whole, as before.

Each decision goes to `.git/gittw-merge.log`, naming the fields where the later side won. After the pull,
`sync` and `pull` do the same for a task the two sides hold in different files (finished and moved to
`completed.data` on one, edited in `pending.data` on the other). `sync` then drops any task still in both
`pending.data` and `completed.data` (keeping the newer copy) and **reports** a recurring template that
ended up with two pending instances (two stations each made one): which to keep is yours to decide.

**A conflict gittw can't merge** (a file other than the task data, both sides changed it): the pull
is undone, the repo is back on its branch with its own commits, and the error names the files
(0.3.2; before, the repo was left stopped mid-rebase and every later sync failed). A sync refuses to
start while a rebase is stopped, and says how to finish or undo it (undoing it loses what `task`
wrote since the pull stopped: copy `*.data` aside first).

**A sync stopped from outside undoes its pull** (0.3.8): a hangup (the terminal or server that started
gittw closed), a terminate or an interrupt during the pull makes gittw undo the rebase before it exits,
so the repo is back on its branch with its own commits. Before, git died with gittw and left the repo
stopped mid-rebase (s5, 2026-10-30: tw-web's auto-sync got a hangup; the phone didn't sync for 16 h).
A SIGKILL can't be caught: a caller's timeout should send SIGTERM first.

**tw-events' files never stop a sync** (0.3.6): `config/my-events.txt` only ever gets lines added,
so it merges as a union (both stations' new events are kept). The files tw-events generates
(`holidays.rc`, `sky.rc`, `mine.rc`) take either side (the `gittw-keep` driver), and after the pull
`sync` runs `events refresh --no-fetch` (tw-events 0.3.1+, offline), which rebuilds them from the merged
settings and events.

**A dropped connection is tried again** (0.3.3): a phone's network drops connections now and then
("Software caused connection abort" in the middle of a pull). A pull or push that fails that way is
retried twice, after 3 and 10 seconds; any other failure is reported at once.

**The mirror gets only what the main remote took** (0.3.7): with two push URLs on `origin`
(Codeberg + GitHub), gittw pushes to the URL `origin` fetches from first, and to the mirror only once
that succeeded. The mirror is a copy that nothing reads, so its push is forced: a mirror left out of
step (a push that reached only it, before 0.3.7) is put right at the next sync. A refusal at the main
remote is a failed sync and the mirror gets nothing; a mirror that's unreachable only warns.

**What `tw` installed** — `config/.tw_manifest`. tw before 2.18.0 wrote it with each station's own
absolute paths, so a shared copy conflicted at every install, and repos stopped tracking it: every
station keeps its own copy through the pull that drops it (`KEEP_WHEN_UNTRACKED`, 0.3.2). tw 2.18.0
writes `~/.task/…` paths, so the file is the same on every station and a repo can track it again
(0.3.4): a station still holding its own untracked copy takes the shared one, and its copy is kept
in `.git/gittw-kept/`. New repos no longer ignore it. Two stations installing the same app no longer
conflict (0.3.8): the manifest merges as a union (each install only adds lines, so both stations' are
kept), and `.tw_manifest.bak`, the manifest before the last install, takes either side (`gittw-keep`).

**Who** (0.5.0) — `gittw.user = sam` in a station's `local.rc` adds a `User: sam` line to its commits, beside
`Station:`. `gittw log` then ends each line with `(sam on s5)`. It's a label, not a login: anyone can claim any
name. Without it nothing changes.

**One task's history** (0.5.0) — `gittw history 12` (an ID, a UUID, or its first 8 characters):

```
ce3d578d  fix the gutter
2026-12-01 17:30  djp on yoga  added "fix the gutter"
2026-12-02 09:12  sam on s5    due 2026-12-20; +roof
2026-12-19 22:14  djp on yoga  completed
```

`task info` shows only the changes made on this station (`undo.data` isn't shared); this reads every station's
from git, as far back as the repo goes. `--json` gives the same to clients. The times are when each change was
committed: the same minute with the auto-commit hook, the next sync without it.

**Recent changes** (0.6.0) — `gittw history` on its own lists the last 20 changes to any task, newest last:

```
2026-12-19 17:30  djp on yoga  ce3d578d  fix the gutter   due 2026-12-20; +roof
2026-12-19 18:02  sam on s5    41f0a9c2  buy shingles     completed
```

Any Taskwarrior filter narrows it: `gittw history project:home -roof`. It picks the tasks that match *now*, so a
task that has since left the project isn't listed; finished ones are, and the active context is ignored. Nothing
typed there can change a task, not even `gittw history 12 delete`. `-n 50` shows more, and `--by sam` (or
`--by s5`) only what that user or station did.

A purge of more than three tasks is one line, `726 tasks  removed from the data files` (0.7.0).

What it has read is kept in `.git/gittw-history.json` (0.7.0; this station's only, never shared, safe to delete), so
only newer commits are read each time: on a phone with 7,400 commits, 0.7 s instead of 3.8.

**Groups** (0.8.0) — `group:` says who a task is shared with (one group, or none: it's private), `user:` whose
task it is. On its own this only marks a task; it's sent once this station is in the group (below). By hand:

```bash
task 42 modify group:dev              # share it; nobody's yet
task 42 modify user:sam               # Sam's
```

Or by rule, in `config/gittw.rc` (or `local.rc`, which wins):

```ini
group.dev.auto = project:tw, project:nb, +dev
```

| Term | Matches |
|---|---|
| `project:tw` | `tw` and `tw.web`, but not `tw2nb` or `tw-web` (Taskwarrior's own `project:tw` matches those too) |
| `project.is:tw` | `tw` alone |
| `+dev` | a tag |
| `desc.has:gittw` | the description contains it, in any case |

A rule applies once, when a task is added, and says so: `gittw: group:dev (project:tw)`. The first group that
matches wins; a group you type wins over any rule; `+private` keeps a task out. Modifying a task never shares it,
so renaming a project can't: `gittw unshared` lists the open tasks a rule matches and no group has. Recurring and
logged tasks are left for you to mark.

| Report | Shows |
|---|---|
| `task share` | everything shared, by group and project |
| `task mine` | shared and yours (`gittw.user` in `local.rc`; without it, nothing) |
| `task others` | shared and someone else's |
| `task unclaimed` | shared, with no `user:` yet |
| `task review` | shared and `state:review` (`+review` too, the tag before 0.12.0) |
| `gittw unshared` | what your rules match and no group has (`--json` for clients) |

**Syncing a group** (0.9.0) — a group is a small private git repo that holds only its tasks, never your `~/.task`.
Everyone in it has their own station, and says who they are: `gittw.user = sam` in `~/.task/local.rc`.

```bash
gittw group create dev git@github.com:you/dev-tasks.git   # whoever starts it, with an empty private repo
gittw group join dev git@github.com:you/dev-tasks.git     # everyone else, once the git host lets them in
gittw sync                                                # your own stations, then each group
gittw group                                               # the groups, and who synced when
gittw group check                                         # shared tasks that need attention
gittw group leave dev                                     # stop on this station; the tasks stay
```

`create` and `join` list the tasks they'd send and ask first (`--yes` doesn't). After that, every open task
you put in the group goes at the next sync, and `sync` says how many are newly shared.

| | |
|---|---|
| What travels | description, status, project, tags, priority, annotations, `user`, `state` (0.12.0), start, due, scheduled, until, and dependencies on tasks also in the group |
| What stays yours | `wait`, every other attribute, and dependencies on private tasks. They survive others' changes |
| What's never sent | tasks tagged `+private`, and recurring templates (their instances go, as plain tasks) |
| Two people change one task | merged field by field, as between your own stations |
| You take a task out (`modify group:`) | it stays yours, with the others' last changes; their copy becomes a deleted task, so nothing they added is lost |
| A task vanishes here (an old backup) | it comes back from the group: only `group:` or `+private` takes one out |

- **Taking a task out doesn't erase it:** the group repo's git history keeps what was sent.
- **Names are labels, not logins:** whoever can push to the repo can change any task in it, under any name. The git
  host decides who that is. Commits to the group carry your `gittw.user` and station, not your email address.
- `gittw history` names the person who made a change, not the station that received it.
- No hook runs on tasks that arrive from a group.
- A hook that allows one active task at a time (`stop-started`) stops the others' too: don't use it with groups.
- The group's copy here is in `~/.task/.git/gittw-groups/`. A station can be in groups without a repo of its own
  anywhere else: `gittw init`, then `join`.

**Claiming a task** (0.13.0) — take a shared task to work on:

```bash
gittw claim 42          # an ID, a UUID or its first 8 characters
```

It syncs first, to see who has it now, and refuses one that's someone else's. Then it sets `user:` to you,
starts it and sets `state:started` (tw-web's Started lane), and syncs again. If someone claimed it in between and
their change came later, it's theirs, and `claim` says so. `--no-start` only takes it; `--no-sync` doesn't sync.

**Handing a task back** (0.12.0) — when you've done a shared task someone else added, give it back for review:

```bash
gittw handback 42 "Fixed in abc1234; tests pass"   # an ID, a UUID or its first 8 characters
```

It annotates the note, stops the task, sets `user:` to whoever added it (from the history; `--to NAME` for
someone else) and `state:review`, then syncs (`--no-sync` doesn't). The task stays open: `task review` lists it,
and they finish it or send it back. `state:` is the field tw-web's Kanban lanes use, so it's in the review lane
too, for everyone in the group: `state` travels. Taskwarrior alone needs no Kanban; gittw defines `state`.

**Checking a group** (0.11.0) — `gittw group check` lists shared tasks that need someone's attention, and what to do:

- **Blocked by a private task:** it depends on an open task of yours that isn't in the group, so the others can't see
  what it waits for. Each station can only tell this about its own private tasks.
- **For someone unknown:** its `user:` isn't anyone who has synced the group (a typo, or someone yet to join).
- **Claimed, and untouched** for more than 7 days (`--days N`). One you've put off yourself (`wait`, or `scheduled`
  ahead) isn't listed.

It changes nothing, and reads what has arrived, so `gittw sync` first. `--json` is for clients.

**News** (0.10.0) — `gittw news` tells what others changed since you last looked, your own tasks first:

```
2 tasks changed by others since 2026-12-20 09:12 (* yours):
* 029c63c8  fix the gutter
      12-20 13:40  sam on s5: started; annotated "needs a longer ladder"
  e8eb451d  buy shingles
      12-20 13:52  sam on s5: completed
```

Looking is what marks it read, on this station only; `--peek` doesn't, and `--json` is for clients (with `--peek`, for a
badge). It reads what has arrived, so `gittw sync` first. "Others" goes by `gittw.user`: what you did on another
station isn't news, as long as that station has your name too. With no name here, it's every other station.

**The clock** (0.5.0) — where two stations change the same field, the later time wins, so a wrong clock wins or
loses unfairly. `gittw sync` compares this station's clock with the git host's (one small HTTPS request, once a
day while it's right) and warns past 60 seconds; it never changes the clock, and no answer means no warning. It
also says so when a commit it pulled is dated in the future. `gittw.clock_check = no` turns it off.

**gc at sync** — with `gc=off` in `.taskrc`, Taskwarrior never renumbers IDs or moves finished tasks
on its own; `gittw sync` runs gc once, right after pulling, when this station is current, and commits
the move. `gittw.gc_at_sync = no` turns that off.

**Last seen** — every sync writes `.stations/<name>` (tracked) with the time, so the other stations know
when this one last synced: "s5 synced 3 h ago" is the hint that it may have changes not pushed yet.

**Auto-commit hook** — `on-exit_gittw.py` runs after every `task` command and commits any changes to `~/.task/`. It uses the modified task description as the commit message. You still push manually (or via `gittw sync`).

The hook is designed to be safe by default:
- Skips silently on read-only operations (export, next, list) — no empty commits
- Skips if git is mid-operation (merge, rebase, cherry-pick in progress)
- All git errors are caught silently — a git failure never blocks a `task` command

## Installation

### Option 1 — Manual (current)

```bash
# Clone the repo
git clone git@github.com:linuxcaffe/gittw.git ~/dev/gittw

# Add to PATH
ln -s ~/dev/gittw/gittw.py ~/.local/bin/gittw

# Install the auto-commit hook
ln -s ~/dev/gittw/on-exit_gittw.py ~/.task/hooks/on-exit_gittw.py
chmod +x ~/.task/hooks/on-exit_gittw.py

# Verify
gittw --help
```

### Option 2 — Android / Termux

gittw runs well in Termux. Taskwarrior 2.6.x must be installed manually — the Termux package manager provides TW3, which is a different codebase.

#### 1. Install Termux prerequisites

Install Termux from [F-Droid](https://f-droid.org/packages/com.termux/) (recommended over the Play Store build), then:

```bash
pkg update && pkg upgrade -y
pkg install python git openssh
```

#### 2. Install Taskwarrior 2.6.x

The Termux `taskwarrior` package is TW3. Taskwarrior 2.6.2 for Termux (the `task2` deb, which `pkg upgrade`
never swaps for 3.x) comes from [taskwarrior-2.6](https://github.com/linuxcaffe/taskwarrior-2.6):

```bash
curl -fsSL https://raw.githubusercontent.com/linuxcaffe/taskwarrior-2.6/main/install.sh | bash
task --version   # should report 2.6.2
```

#### 3. Install gittw

```bash
git clone https://github.com/linuxcaffe/gittw.git ~/dev/gittw
mkdir -p ~/.local/bin
ln -s ~/dev/gittw/gittw.py ~/.local/bin/gittw
chmod +x ~/dev/gittw/gittw.py
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
source ~/.bashrc
gittw --help
```

#### 4. Add your phone's SSH key to GitHub

Generate a key on the phone, then add it from a desktop machine that already has the `gh` CLI authenticated — no GitHub web interface needed:

```bash
# On the phone:
ssh-keygen -t ed25519 -C "termux-phone"
cat ~/.ssh/id_ed25519.pub
# Copy the output

# On your desktop:
gh ssh-key add - --title "termux-phone" <<< "paste-key-here"
```

#### 5. Clone your existing task data

If you already have a gittw remote, clone it directly — your tasks and config arrive immediately:

```bash
# If ~/.task was created by a prior `task` invocation, remove it first:
rmdir ~/.task
git clone git@github.com:you/tasks-private.git ~/.task

# Wire up ~/.taskrc if you tracked it (symlink it from the cloned copy):
ln -s ~/.task/.taskrc ~/.taskrc

gittw init      # writes .gitignore, verifies setup
```

If starting fresh with no existing remote, use `gittw init` to create one and then `gittw push --set-upstream` after adding a remote.

#### 6. Install the auto-commit hook

```bash
ln -s ~/dev/gittw/on-exit_gittw.py ~/.task/hooks/on-exit_gittw.py
chmod +x ~/.task/hooks/on-exit_gittw.py
```

#### 7. Verify

```bash
task next
gittw status
gittw sync
```

From this point, daily use is identical to any other machine: `gittw sync` before and after a work session.

### Option 3 — Via [awesome-taskwarrior](https://github.com/linuxcaffe/awesome-taskwarrior)

```bash
tw -I gittw
```

Installs `gittw` to `~/.task/scripts/`, its two hooks to `~/.task/hooks/`, and two files in `~/.task/config/`:
`gittw.rc` (settings only gittw reads) and `share.rc` (the `group:` and `user:` attributes and their reports,
included from `included.rc`). Auto-commit is on by default; the on-add hook does nothing until you write a rule.

## Configuration

`gittw` reads `TW_TASK_DIR` if set; otherwise operates on `~/.task/`.

### ~/.task/config/gittw.rc

```ini
gittw.autocommit  = yes   # no: the hook stays installed but doesn't commit
gittw.gc_at_sync  = yes   # no: sync doesn't run Taskwarrior's gc after pulling
```

`gittw.device` (this station's name) goes in `~/.task/local.rc`, which is per station and untracked;
a `gittw.*` setting there also wins over `gittw.rc`.

The hook reads this file directly (calling `task` from inside a hook would be slow). To take the hook out
of the chain entirely, use [hook-ctrl](https://github.com/linuxcaffe/tw-hook-ctrl). Each commit costs
about 30 ms.

### ~/.taskrc

`~/.taskrc` is your Taskwarrior config — UDAs, report definitions, theme, hooks settings. It lives outside `~/.task/` by default, which means it would be missed by a naive git sync.

`gittw init` detects this and offers to move `~/.taskrc` into `~/.task/.taskrc` and replace it with a symlink. Taskwarrior finds it transparently; gittw tracks it automatically.

To do it manually:

```bash
mv ~/.taskrc ~/.task/.taskrc
ln -s ~/.task/.taskrc ~/.taskrc
```

On a new machine cloned from your remote, the file arrives as `~/.task/.taskrc`. Create the symlink once after cloning:

```bash
ln -s ~/.task/.taskrc ~/.taskrc
```

The `.gitignore` written by `gittw init` excludes runtime-only files by default:

```
# Taskwarrior runtime — local only, do not sync
undo.data
backlog.data
*.lock

# Debug and cache logs
logs/
**/logs/

# Runtime-written state files (change on every task command)
config/nag-state.rc
config/tod.rc

# Editor artifacts — never commit
*.swp
*.history

# awesome-taskwarrior installed packages — reinstall from registry on each machine
awesome-taskwarrior/

# Uncomment to exclude machine-specific managed dirs:
# hooks/
# scripts/
# themes/
```

Whether to sync `hooks/` and `scripts/` depends on whether those dirs contain the same content on all your machines. If you manage them with awesome-taskwarrior, exclude them and reinstall per machine.

### Encrypting credential files with git-crypt

Config files like `*.rc` are useful to sync across machines. Some of those files may contain credentials (API keys, bot tokens, etc.). To sync them safely without storing plaintext secrets on GitHub:

```bash
# Install git-crypt
sudo apt install git-crypt          # Debian/Ubuntu
brew install git-crypt              # macOS

# Initialise in your ~/.task repo
cd ~/.task
git-crypt init

# Mark credential files for encryption
cat >> .gitattributes << 'EOF'
*.creds filter=git-crypt diff=git-crypt
EOF

# Add and commit — git-crypt encrypts them automatically
git add .gitattributes config/*.creds
git commit -m "git-crypt: encrypt credential files"

# Export the key — keep this safe, outside the repo
git-crypt export-key ~/.git-crypt-task.key
```

To unlock on another device (one-time setup after cloning):

```bash
git-crypt unlock /path/to/.git-crypt-task.key
```

**The key must travel via a secure channel** (local network copy, USB, Signal self-message) — never through the git repo or email.

After unlocking, `gittw sync` works normally: credentials are encrypted at rest in the repo and decrypted transparently on unlocked machines.

## Usage

```bash
gittw init                          # set up ~/.task/ as a git repo (fresh or existing)
gittw init git@github.com:u/r.git  # same, and set the remote in one step

gittw status                        # working tree, ahead/behind, incoming by station, stations last seen
gittw status --fetch --json         # the same, fetched first, as JSON
gittw setup                         # configure this clone's merge driver (sync does it too)
gittw log                           # last 10 commits, and who made each
gittw history                       # the last 20 changes to any task, and who made them
gittw history 12                    # everything that happened to task 12 (--json for clients)
gittw history project:home -n 50    # the last 50 changes to the tasks a filter matches; --by NAME for one person
gittw group                         # your groups; create, join, check and leave (above)
gittw unshared                      # open tasks a group rule matches and no group has (--json for clients)
gittw news                          # what others changed since you last looked (--peek: and don't count it)
gittw log -n 20                     # last 20 commits

gittw pull                          # commit local changes, then pull --rebase
gittw push                          # commit local changes, then push
gittw push --set-upstream           # first push to a new remote

gittw sync                          # commit + pull --rebase + push (standard daily use)

gittw remote add git@github.com:u/r.git      # add origin
gittw remote set-url git@github.com:u/r.git  # update origin
gittw remote show                            # list remotes
```

All commands work with `TW_TASK_DIR` set — the `td` alias used in B+C isolation works as-is.

## Example workflow

First-time setup on a new machine:

```
1.  git clone git@github.com:you/tasks-private.git ~/.task       # pull existing task data
2.  ln -s ~/.task/.taskrc ~/.taskrc                               # wire up config (if you tracked it)
3.  gittw init                                                     # write .gitignore, set things up
4.  git-crypt unlock ~/.git-crypt-task.key                         # decrypt credentials (if using git-crypt)
5.  ln -s ~/dev/gittw/on-exit_gittw.py ~/.task/hooks/on-exit_gittw.py  # install hook
6.  gittw push --set-upstream                                      # first push from this machine
```

Daily use:

```
1.  gittw sync          # pull latest from hub before starting work
    task next           # work normally — hook auto-commits each change
2.  gittw sync          # push when done (or leaving the machine)
```

### tw sync integration

If you use the [awesome-taskwarrior](https://github.com/linuxcaffe/awesome-taskwarrior) `tw` wrapper, `tw sync` routes to `gittw sync` automatically. Register the shim:

```bash
# Install the shim
cp ~/dev/gittw/tw-sync.sh ~/.task/scripts/tw-sync
chmod +x ~/.task/scripts/tw-sync

# Register with the tw wrapper
echo 'sync|tw-sync|Git-based sync (gittw)|command' >> ~/.task/config/.tw_wrappers
```

### tw-web Sync button

If you run [tw-web](https://github.com/linuxcaffe/tw-web), the hamburger menu Sync button calls `POST /api/sync` on the Flask backend, which runs `gittw sync`. No additional configuration needed once gittw is in `$PATH`.

## Project status

Core `init`, `sync`, `push`, `pull`, `status`, and `log` commands work. `tw sync` wrapper and tw-web `/api/sync` endpoint are implemented. The following are not yet implemented:

- Conflict resolution guidance for a rebase conflict in a file other than the task data

## Further reading

- [awesome-taskwarrior](https://github.com/linuxcaffe/awesome-taskwarrior) — the ecosystem this tool belongs to
- [Taskwarrior hook documentation](https://taskwarrior.org/docs/hooks/) — on-exit hook API
- [git rebase documentation](https://git-scm.com/docs/git-rebase) — how `pull --rebase` keeps history linear

## Metadata

- License: MIT
- Language: Python 3
- Requires: Git, Python 3.6+
- Platforms: Linux, Android (Termux)
- Version: 0.13.0
