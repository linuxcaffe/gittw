#!/usr/bin/env python3
"""on-add_zz-gittw.py — put a new task in a group (group:dev) when one of your rules matches it.

Rules: group.<name>.auto = project:tw, +dev   in ~/.task/config/gittw.rc, or local.rc (which wins).
None set, or a task that has a group or is tagged +private: the task passes through untouched.
Only on add, never on modify, so moving a task to another project can't share it; `gittw unshared`
lists what a rule matches and no group has. zz-: after the hooks that set tags (wikitags) or a project.
"""
import os as _os_timing, time as _time_module
if _os_timing.environ.get('TW_TIMING'):
    import atexit as _atexit
    _t0 = _time_module.perf_counter()

    def _report_timing(_f=__file__):
        elapsed = (_time_module.perf_counter() - _t0) * 1000
        import os.path as _osp
        print(f"[timing] {_osp.basename(_f)}: {elapsed:.1f}ms", file=__import__('sys').stderr)

    _atexit.register(_report_timing)

import os
import sys


def read_rules(task_dir):
    """[(group, [term, …])] in the order written; local.rc's rule for a group replaces gittw.rc's."""
    rules = {}
    for name in (os.path.join('config', 'gittw.rc'), 'local.rc'):
        try:
            with open(os.path.join(task_dir, name), encoding='utf-8') as f:
                for line in f:
                    key, sep, value = line.split('#', 1)[0].partition('=')
                    parts = key.strip().split('.')
                    if sep and len(parts) == 3 and parts[0] == 'group' and parts[1] and parts[2] == 'auto':
                        rules[parts[1]] = [t.strip() for t in value.split(',') if t.strip()]
        except OSError:
            pass
    return list(rules.items())


def term_matches(term, task):
    """One term of a rule: +tag, project:x (x and x.anything, not xy), project.is:x, desc.has:text.
    None for a term gittw doesn't know, which never matches."""
    if term.startswith('+') and len(term) > 1:
        return term[1:] in (task.get('tags') or [])
    key, sep, value = term.partition(':')
    if not sep or not value:
        return None
    project = task.get('project') or ''
    if key in ('project', 'proj', 'pro'):
        return project == value or project.startswith(value + '.')
    if key in ('project.is', 'proj.is', 'pro.is'):
        return project == value
    if key in ('description.has', 'desc.has'):
        return value.lower() in (task.get('description') or '').lower()
    return None


def group_for(task, rules):
    """(group, the term that matched) for a task no one has placed yet, else None."""
    if task.get('group') or 'private' in (task.get('tags') or []):
        return None
    for group, terms in rules:
        for term in terms:
            if term_matches(term, task):
                return group, term
    return None


def stampable(task):
    """Open, one-off tasks: which station spawns a shared recurring task isn't settled yet."""
    return (task.get('status') in ('pending', 'waiting')
            and not any(task.get(k) for k in ('recur', 'parent', 'r', 'rtemplate')))


def main():
    line = sys.stdin.readline()
    out, note = line.rstrip('\n'), ''
    try:
        rules = read_rules(os.environ.get('TW_TASK_DIR') or os.path.expanduser('~/.task'))
        if rules:
            import json
            task = json.loads(line)
            hit = group_for(task, rules) if stampable(task) else None
            if hit:
                task['group'] = hit[0]
                out, note = json.dumps(task, ensure_ascii=False), f'gittw: group:{hit[0]} ({hit[1]})'
    except Exception:
        out, note = line.rstrip('\n'), ''   # never stop an add
    sys.stdout.buffer.write((out + '\n' + (note + '\n' if note else '')).encode('utf-8', 'surrogateescape'))


if __name__ == '__main__':
    main()
