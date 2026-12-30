- Project: https://github.com/linuxcaffe/gittw
- Issues:  https://github.com/linuxcaffe/gittw/issues

# gittw

[![tests](https://raw.githubusercontent.com/linuxcaffe/gittw/badges/tests-main.svg)](https://github.com/linuxcaffe/gittw/actions/workflows/tests.yml)

**A Taskserver syncs your tasks. gittw syncs your whole Taskwarrior.**

Your tasks are only half of it. The other half is what you've built around them: reports, contexts, UDAs, urgency,
hooks, scripts, themes. gittw keeps all of it, the whole `~/.task` folder, in a private git repository of yours, so
every device has the same Taskwarrior.

| Travels between your devices | Taskserver | gittw |
|---|---|---|
| Tasks, pending and completed | yes | yes |
| Your settings: reports, contexts, urgency, UDAs | no | yes |
| Hooks, scripts, themes, and apps you installed with `tw -I` | no | yes |
| Who changed what, when, on which device | no | yes |

- **Sync your devices.** Work on any of them, online or not. Change the same task in two places and both changes are
  kept, field by field.
- **Share some tasks with other people,** and only those. The rest stays private.
- **See what happened.** Every change to every task, and who made it. Undo any of it.

There is no account and no service: just git, and a repository on a host you choose.

**Contents:** [Quick start](#quick-start) · [A new station](#a-new-station) · [Every day](#every-day) ·
[Share tasks with other people](#share-tasks-with-other-people) · [See what happened](#see-what-happened) ·
[Commands](#commands) · [Settings](#settings) · [Good to know](#good-to-know)

## Quick start

First make an **empty, private** repository on GitHub, Codeberg or any other git host: no README in it. This device
has to be able to push to it. Then:

```bash
tw -I gittw                                   # needs awesome-taskwarrior's tw
gittw init git@github.com:you/tasks.git       # your ~/.task, connected to that repository
gittw sync                                    # send it
```

`init` offers to move your `.taskrc` into `~/.task` and leave a link in its place. Say yes: that's where your reports
and contexts are, and it can't travel otherwise.

No `tw`? [Get awesome-taskwarrior](https://github.com/linuxcaffe/awesome-taskwarrior#install), or
[install gittw by hand](https://github.com/linuxcaffe/gittw/blob/main/DEVELOPERS.md#installing-by-hand).

## A new station

A *station* is one of your devices. The next one gets everything at once. Install Taskwarrior and git on it, then:

```bash
mv ~/.task ~/.task.before                          # only if there is one already: look in it for tasks first
git clone git@github.com:you/tasks.git ~/.task     # your tasks, settings, hooks and scripts
ln -s ~/.task/.taskrc ~/.taskrc                    # move an existing ~/.taskrc aside first
echo 'gittw.device = laptop' >> ~/.task/local.rc   # a name for this station
~/.task/scripts/gittw sync
```

Put `~/.task/scripts` on your `PATH` and it's just `gittw sync` from then on. `local.rc` is for this station alone: it
never travels, so settings that should differ go there.

**An Android phone?** [mobilize](https://github.com/linuxcaffe/tw-mobilize) does all this for you.

## Every day

```bash
gittw sync        # get what's new, send what you changed
gittw status      # what's waiting, here and there, and when each station last synced
gittw undo        # pick an earlier moment and go back to it
```

Use Taskwarrior as always. Every change is saved in git as you make it, and `sync` moves it between stations.

- **Nothing to merge by hand.** One task changed on two stations: each field takes the side that changed it, and the
  later one if both did. Tags and annotations from both are kept. A task finished anywhere stays finished.
- **You can't break it by interrupting it.** A sync that's cut off undoes itself, and you can go on working while one
  runs.
- **Undo can be undone.** It adds a new step and never rewrites the old ones.

What's outside `~/.task` doesn't travel: Taskwarrior itself, and programs a hook needs. Install those on each station.

## Share tasks with other people

A **group** is a small private repository that holds only that group's tasks. Everyone keeps their own Taskwarrior and
their own private tasks.

```bash
echo 'gittw.user = sam' >> ~/.task/local.rc                # your name, on each of your stations
gittw group create dev git@github.com:you/dev-tasks.git    # one of you, with an empty private repository
gittw group join dev git@github.com:you/dev-tasks.git      # everyone else, once they have access to it
```

Both show which tasks they'd send, and ask first. From then on `gittw sync` syncs your groups too.

```bash
task 42 modify group:dev                        # share a task
gittw claim 42                                  # take one, and start it
gittw handback 42 "Fixed, please check"         # done: back to whoever added it, for review
```

`claim` won't take a task that's someone else's. In [tw-web](https://github.com/linuxcaffe/tw-web)'s Kanban, a claimed
task moves to Started and a handed-back one to Review.

| Report | Shows |
|---|---|
| `task share` | everything shared, by group, and who has it |
| `task mine`, `task others` | shared and yours, or someone else's |
| `task unclaimed` | shared, and free to take |
| `task review` | waiting for someone to look at it |

A task is in one group or none, and `task user:sam` shows one person's.

Your task 12 isn't their task 12: the number differs per station. The short UUID in these reports is the same for
everyone, so use that one when you talk about a task.

**Share by rule.** A line in `~/.task/config/gittw.rc` puts new tasks in a group as you add them, and says so:

```ini
group.dev.auto = project:tw, project:nb, +dev
```

It only ever looks at new tasks, so changing a task never shares it by surprise. `+private` keeps one out, and
`gittw unshared` lists older tasks that would have matched. Rules can match
[more than this](https://github.com/linuxcaffe/gittw/blob/main/DEVELOPERS.md#rules).

**What the others see**

| | |
|---|---|
| Sent | description, status, project, tags, priority, annotations, dates, `user`, `state`, and dependencies within the group |
| Stays yours | `wait`, any other field, and that it depends on a private task of yours |
| Never sent | anything tagged `+private`, your settings, your hooks |

- **To stop sharing a task,** `task 42 modify group:`. You keep it, and it disappears for the others. The group's git
  history still has what you sent before.
- **Names are labels, not logins.** Whoever can push to the group's repository can change its tasks, under any name.
  Your email address is never in it.
- **Don't combine groups with a hook that allows one active task at a time** (stop-started): it would stop the others'
  tasks too.
- `gittw group check` finds shared tasks that got stuck, and `gittw group leave dev` stops syncing a group here.

## Keep a copy on a USB key

```bash
gittw archive /media/you/KEY    # the first time, say where
gittw archive                   # after that: every mounted drive that has a tw-archives folder
```

Each archive is a dated folder with everything needed to start over on a bare machine, without a network: your tasks and
their whole history, settings, hooks and scripts, and the tasks once more as plain JSON. On the new machine, `bash
restore.sh` in that folder puts it all back. It never touches a `~/.task` that's already there.

It keeps the last archive of each of 7 days and 4 weeks, and makes none when nothing has changed. **Anyone who finds the
key can read your tasks**; `--encrypt` asks for a passphrase. Taskwarrior itself isn't in it.

## See what happened

```
$ gittw history 12
ce3d578d  fix the gutter
2026-12-01 17:30  djp on yoga  added "fix the gutter"
2026-12-02 09:12  sam on s5    due 2026-12-20; +roof
2026-12-19 22:14  djp on yoga  completed
```

`gittw history project:home` does it for every task that matches, and `gittw history` alone shows the latest changes.
`--by sam` narrows it to a person or a station, and `-n 50` shows more.

`gittw news` is what the others did since you last looked, with your own tasks first:

```
$ gittw news
2 tasks changed by others since 2026-12-20 09:12 (* yours):
* 029c63c8  fix the gutter
      12-20 13:40  sam on s5: started; annotated "needs a longer ladder"
  e8eb451d  buy shingles
      12-20 13:52  sam on s5: completed
```

## Commands

```bash
gittw sync                      # get what's new, send what's changed; your groups too
gittw status                    # what's waiting, and when each station last synced
gittw undo                      # go back to an earlier moment

gittw claim TASK                # take a shared task
gittw handback TASK ["note"]    # give it back for review
gittw group                     # your groups; also: create, join, check, leave
gittw unshared                  # tasks a rule would share, that aren't

gittw history [TASK | FILTER]   # what changed, when, and who did it
gittw news                      # what others changed since you last looked
gittw log                       # the latest commits

gittw archive [FOLDER]          # everything on a USB key, with a script that puts it back

gittw init [REPOSITORY]         # set up syncing
gittw remote show               # which repository; also: add, set-url
```

A TASK is its number, its UUID, or the short one. `gittw COMMAND --help` says more.

## Settings

In `~/.task/config/gittw.rc` for all your stations, or in `~/.task/local.rc` for this one, which wins:

| Setting | Default | |
|---|---|---|
| `gittw.device` | the hostname | this station's name (in `local.rc`) |
| `gittw.user` | (none) | your name, for groups and history (in `local.rc`, on each of your stations) |
| `gittw.autocommit` | `yes` | `no`: changes are saved in git only when you sync |
| `group.NAME.auto` | (none) | which new tasks go in group NAME |
| `gittw.archive_with` | (none) | other folders for `gittw archive`, such as your notes |

[Two more](https://github.com/linuxcaffe/gittw/blob/main/DEVELOPERS.md#settings-in-full) you'll rarely need.

## Good to know

- **Keep the repository private, and yours alone.** Hooks and scripts travel too, and they are programs that run on every
  station. To work with others, use a group: it carries tasks and nothing else.
- **Passwords and API keys** in your config files travel along. [git-crypt](https://github.com/linuxcaffe/gittw/blob/main/DEVELOPERS.md#credentials-git-crypt) keeps them
  encrypted in the repository.
- **Something that belongs on one machine only?** Add that file to `~/.task/.gitignore`.
- **Already using a Taskserver?** Nothing changes until you say so: `task sync` goes on using it. But choose one for your
  devices. Syncing the same tasks both ways leads to trouble.
- **Is it tested?** After every push, with real Taskwarrior and real git: stations editing the same task, syncs cut off
  halfway, changes made in the middle of one.
- **How does it work,** or want to change it? [DEVELOPERS.md](https://github.com/linuxcaffe/gittw/blob/main/DEVELOPERS.md) has the merging, the hooks, the files and the
  version history.

## About

- License: MIT
- Requires: Git, Python 3.10+, Taskwarrior 2.6
- Runs on: Linux, Android (Termux)
- Version: 0.16.0
