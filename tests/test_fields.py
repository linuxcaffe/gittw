"""Merging one task changed on both sides, field by field: the pure merge, then two real stations
(test_sync's fixture: a throwaway remote, real `task`). Never touches ~/.task."""
import time

import pytest

from test_sync import U1, U2, gittw, line, no_conflict_markers, stations  # noqa: F401

LATER = 1.1     # `modified` is in whole seconds


def merged(base, ours, theirs):
    [out], notes = gittw.merge_data([base], [ours], [theirs])
    return dict(gittw.parse_task(out)), notes, out


# ── the pure merge ────────────────────────────────────────────────────────────

def test_different_fields_are_both_kept_whichever_is_later():
    base = line(U1, 'one', 1, due='10')
    for mo, mt in ((5, 3), (3, 5)):
        t, notes, _ = merged(base, line(U1, 'renamed', mo, due='10'), line(U1, 'one', mt, due='20'))
        assert (t['description'], t['due'], t['modified']) == ('renamed', '20', '5')
        assert 'changed on both sides' in notes[0] and 'kept the later' not in notes[0]


def test_the_same_field_keeps_the_later_and_names_it():
    t, notes, _ = merged(line(U1, 'one', 1), line(U1, 'a', 5, due='20'), line(U1, 'b', 7, project='p'))
    assert (t['description'], t['due'], t['project']) == ('b', '20', 'p')
    assert 'description' in notes[0] and 'due' not in notes[0]


def test_a_field_removed_on_one_side_is_removed():
    t, _, _ = merged(line(U1, 'one', 1, due='10'), line(U1, 'one', 2), line(U1, 'two', 3, due='10'))
    assert 'due' not in t and t['description'] == 'two'


def test_annotations_from_both_sides_are_kept():
    t, _, _ = merged(line(U1, 'one', 1), line(U1, 'one', 2, annotation_100='a'), line(U1, 'one', 3, annotation_200='b'))
    assert t['annotation_100'] == 'a' and t['annotation_200'] == 'b'


@pytest.mark.parametrize('attr, prefix, x, y, z', [('tags', 'tags_', 'x', 'y', 'z'),
                                                   ('depends', 'dep_', U2, U2.replace('2', '4'), U2.replace('2', '5'))])
def test_lists_merge_by_entry_and_agree_with_their_entries(attr, prefix, x, y, z):
    def l(m, *items):
        return line(U1, 'one', m, **{attr: ','.join(items)}, **{prefix + i: 'x' for i in items})
    t, _, _ = merged(l(1, x, y), l(2, x, y, z), l(3, y))        # ours adds z, theirs removes x
    assert set(t[attr].split(',')) == {y, z}
    assert {k for k in t if k.startswith(prefix)} == {prefix + y, prefix + z}


def test_a_list_emptied_is_gone():
    b = line(U1, 'one', 1, tags='x', tags_x='x')
    t, _, _ = merged(b, line(U1, 'one', 2), line(U1, 'two', 3, tags='x', tags_x='x'))
    assert not [k for k in t if k.startswith('tags')]


@pytest.mark.parametrize('end', ['completed', 'deleted'])
@pytest.mark.parametrize('other', [{'start': '4'}, {'wait': '99', 'status': 'waiting'}, {'due': '9'}])
def test_finished_stays_finished_under_a_later_edit(end, other):
    t, _, _ = merged(line(U1, 'one', 1), line(U1, 'one', 3, status=end, end='3'), line(U1, 'one', 9, **other))
    assert t['status'] == end and t['end'] == '3' and 'start' not in t


def test_status_and_end_come_from_one_side():
    t, _, _ = merged(line(U1, 'one', 1), line(U1, 'one', 3, status='completed', end='3'),
                     line(U1, 'one', 5, status='deleted', end='5'))
    assert (t['status'], t['end']) == ('deleted', '5')


def test_a_reopened_task_stays_open():
    done = line(U1, 'one', 1, status='completed', end='1')
    t, _, _ = merged(done, line(U1, 'one', 2), line(U1, 'one', 3, status='completed', end='1', annotation_3='n'))
    assert t['status'] == 'pending' and 'end' not in t and t['annotation_3'] == 'n'


def test_recurrence_fields_come_from_one_side_but_a_spawn_is_separate():
    b = dict(r='1w', type='period', rlast='3')
    t, _, _ = merged(line(U1, 'one', 1, **b), line(U1, 'one', 2, **dict(b, r='2w')),
                     line(U1, 'one', 3, **dict(b, type='chain')))
    assert (t['r'], t['type']) == ('1w', 'chain')
    t, _, _ = merged(line(U1, 'one', 1, **b), line(U1, 'one', 2, **dict(b, r='2w')),
                     line(U1, 'one', 3, **dict(b, rlast='4')))
    assert (t['r'], t['rlast']) == ('2w', '4')


def test_a_computed_end_date_keeps_the_times_it_was_computed_from():
    t, _, _ = merged(line(U1, 'one', 1, due='10', duration='5', edate='15'),
                     line(U1, 'one', 2, due='20', duration='5', edate='25'),
                     line(U1, 'one', 3, due='10', duration='7', edate='17'))
    assert (t['due'], t['duration'], t['edate']) == ('10', '7', '17')


def test_escaped_text_is_carried_through_untouched():
    odd = r'say \"hi\" uuid: &open;x&close; caf\u00e9 \\ é 🌱'
    t, _, out = merged(line(U1, 'one', 1), line(U1, odd, 2), line(U1, 'one', 3, due='9'))
    assert t['description'] == odd and f'description:"{odd}"' in out and t['due'] == '9'


def test_a_line_it_cannot_parse_keeps_the_later_line_whole():
    broken = f'[description:"odd "quote" here" modified:"9" uuid:"{U1}"]'
    [out], notes = gittw.merge_data([line(U1, 'one', 1)], [line(U1, 'ours', 5)], [broken])
    assert out == broken and 'kept the later' in notes[0]


def test_parsing_and_writing_a_line_gives_it_back():
    l = line(U1, r'a \"b\"', 1, tags='x', tags_x='x')
    assert gittw.parse_task(l) and gittw.write_task(gittw.parse_task(l)) == \
        '[' + ' '.join(sorted(l[1:-1].replace(r'a \"b\"', 'Q').split())).replace('Q', r'a \"b\"') + ']'
    assert gittw.parse_task('{"uuid":"x"}') is None and gittw.parse_task('') is None


# ── two stations ──────────────────────────────────────────────────────────────

def settle(a, b):
    """Sync a, then b (which merges), then a again; both must hold the same single task."""
    a.gittw('sync'); b.gittw('sync'); a.gittw('sync')
    found = []
    for st in (a, b):
        no_conflict_markers(st)
        assert not set(st.uuids_in('pending.data')) & set(st.uuids_in('completed.data')), f'{st.name}: in both files'
        [t] = st.tasks()
        t.pop('id'); t.pop('urgency')
        found.append(t)
    assert found[0] == found[1]
    return found[0]


def test_stations_edit_different_fields_of_one_task(stations):
    a, b = stations
    a.task('1', 'modify', 'due:2030-01-01', '+fromA')
    time.sleep(LATER)
    b.task('1', 'annotate', 'from b'); b.task('1', 'modify', 'project:home', '+fromB')
    t = settle(a, b)
    assert t['due'] and t['project'] == 'home' and len(t['annotations']) == 1
    assert sorted(t['tags']) == ['fromA', 'fromB']


def test_several_commits_on_each_side(stations):
    a, b = stations
    for st, words in ((a, ('project:x', 'priority:H')), (b, ('+t1', '+t2'))):
        for w in words:
            st.task('1', 'modify', w)
            st.git('commit', '-qam', w)
    t = settle(a, b)
    assert (t['project'], t['priority'], sorted(t['tags'])) == ('x', 'H', ['t1', 't2'])


@pytest.mark.parametrize('verb', ['done', 'delete'])
@pytest.mark.parametrize('finisher', [0, 1])
def test_finished_on_one_edited_later_on_the_other(stations, verb, finisher):
    first, second = stations
    fin, ed = (first, second) if finisher == 0 else (second, first)
    fin.task('1', verb)
    fin.task('rc.gc=on', 'count')                  # gc moves it to completed.data before any sync
    assert fin.uuids_in('pending.data') == []
    time.sleep(LATER)
    ed.task('1', 'modify', '+later', 'project:home')
    t = settle(first, second)
    assert t['status'] == ('completed' if verb == 'done' else 'deleted')
    assert t['tags'] == ['later'] and t['project'] == 'home'


def test_finished_on_both_with_different_edits(stations):
    a, b = stations
    for st, word in ((a, 'project:home'), (b, '+b')):
        st.task('1', 'modify', word); st.task('1', 'done'); st.task('rc.gc=on', 'count')
    t = settle(a, b)
    assert t['status'] == 'completed' and t['project'] == 'home' and t['tags'] == ['b']


def test_a_plain_pull_settles_it_too(stations):
    a, b = stations
    a.task('1', 'done'); a.gittw('sync')
    time.sleep(LATER)
    b.gittw('setup'); b.task('1', 'modify', '+later')
    b.gittw('pull')
    [t] = b.tasks()
    assert t['status'] == 'completed' and t['tags'] == ['later']
    assert 'data' not in b.git('status', '--porcelain'), 'what it settled is committed'
