"""Data files with JSON lines in them (data.format=json, Taskwarrior 2.7), alone or among FF4 ones."""
import json
import re

import pytest

from test_sync import U1, U2, gittw, line, no_conflict_markers, run, stations  # noqa: F401

D1, D2, D3, D4 = '1700000001', '1700000002', '1700000003', '1700000004'


@pytest.fixture(autouse=True)
def udas(monkeypatch):
    monkeypatch.setattr(gittw, 'uda_types', lambda: {'eta': 'date', 'size': 'numeric'})


def ff4(modified=D1, **kw):
    return gittw.write_task({'description': 'one', 'entry': D1, 'modified': modified, 'status': 'pending',
                             'uuid': U1, **kw})


def js(modified=D1, **kw):
    return gittw.write_json(gittw.parse_task(ff4(modified, **kw)))


RICH = dict(description='a \\"q\\" \\\\ &open;x&close; http:\\/\\/é \\t.', due=D3, eta=D4, size='5', project='a.b',
            tags='x,y', tags_x='x', tags_y='x', depends=U2, **{'dep_' + U2: 'x', 'annotation_1700000009': 'n: \\"m\\"'})


def test_a_line_has_the_same_attributes_either_way():
    j = js(**RICH)
    assert json.loads(j)['due'] == '20231114T221323Z' and json.loads(j)['size'] == 5
    assert json.loads(j)['description'] == 'a "q" \\ [x] http://é \t.'
    assert gittw.parse_task(j) == gittw.parse_task(ff4(**RICH))
    assert gittw.write_json(gittw.parse_task(j)) == j
    assert gittw._uuid(j) == U1 and gittw._stamp(j) == int(D1) and gittw._field(j, 'status') == 'pending'


@pytest.mark.parametrize('formats', ['jjj', 'fjj', 'fjf', 'ffj', 'jff', 'jfj', 'jjf'])
def test_fields_merge_whatever_the_formats(formats):
    base, ours, theirs = (js if f == 'j' else ff4 for f in formats)
    common = dict(due=D3, eta=D4, size='5')
    [out], notes = gittw.merge_data(
        [base(D1, tags='x', tags_x='x', **common)],
        [ours(D2, tags='x,y', tags_x='x', tags_y='x', project='p', annotation_1700000005='a', **common)],
        [theirs(D3, tags='x,z', tags_x='x', tags_z='x', priority='H', annotation_1700000006='b', **common)])
    t = gittw.parse_task(out)
    assert (t['project'], t['priority'], t['modified']) == ('p', 'H', D3)
    assert set(t['tags'].split(',')) == {'x', 'y', 'z'} and {'tags_x', 'tags_y', 'tags_z'} <= set(t)
    assert (t['annotation_1700000005'], t['annotation_1700000006']) == ('a', 'b')
    assert (t['due'], t['eta'], float(t['size'])) == (D3, D4, 5)
    assert 'kept the later' not in notes[0], 'dates and numbers written differently are no change'
    assert out[0] == ('{' if 'j' in formats[1:] else '[')


def test_a_date_uda_this_station_does_not_know(monkeypatch):
    b, o, t = ff4(D1, eta=D4), js(D2, eta=D4, project='p'), ff4(D3, eta=D4, priority='H')
    monkeypatch.setattr(gittw, 'uda_types', dict)
    [out], notes = gittw.merge_data([b], [o], [t])
    assert 'eta' not in notes[0] and json.loads(out)['eta'] in (D4, '20231114T221324Z')
    assert json.loads(out)['project'] == 'p' and json.loads(out)['priority'] == 'H'


def test_a_new_format_alone_is_no_change():
    changed = ff4(D2, project='p')
    out, notes = gittw.merge_data([ff4()], [js()], [changed])
    assert gittw.parse_task(out[0])['project'] == 'p' and not notes
    assert gittw.merge_data([ff4()], [js()], []) == ([], []), 'a purge is not undone by it'
    assert gittw.merge_data([ff4()], [], [js()]) == ([], [])
    assert gittw.task_changes(ff4(**RICH), js(**RICH)) == []
    assert gittw.task_changes(ff4(), js(D2, project='p')) == ['project p']


@pytest.mark.parametrize('bad', ['{"description":"no uuid"}', '{"uuid":"' + U1 + '"', '[description:"x"]', 'junk'])
@pytest.mark.parametrize('side', [0, 1, 2])
def test_a_line_without_a_uuid_stops_the_merge(bad, side):
    sides = [[ff4()], [ff4()], [ff4()]]
    sides[side].append(bad)
    with pytest.raises(gittw.UnreadableLine):
        gittw.merge_data(*sides)


@pytest.mark.parametrize('odd', ['"x":{"a":1}', '"x":null', '"due":"soon"', '"annotations":[{"entry":"1"}]', '"tags":[1]'])
def test_an_odd_line_is_kept_whole_if_it_is_the_later(odd):
    o = js(D3)[:-1] + ',' + odd + '}'
    if odd.startswith('"tags"'):
        o = js(D3)[:-1] + ',"tags":[{"a":1}]}'
    out, notes = gittw.merge_data([ff4()], [o], [ff4(D2, project='p')])
    assert out == [o] and 'kept the later (ours)' in notes[0]


# ── two real stations ─────────────────────────────────────────────────────────

def to_json(st):
    """Every line as JSON, as a data.format=json station has them."""
    for f in gittw.DATA_FILES:
        p = st.path / f
        if p.exists():
            p.write_text(''.join(gittw.write_json(gittw.parse_task(l)) + '\n' for l in gittw._read_lines(p)))


@pytest.mark.parametrize('both', [False, True])
def test_two_stations(stations, both):
    a, b = stations
    a.task('add', '--', 'second [x] "q"')
    a.gittw('sync')
    b.gittw('sync')
    before = {t['uuid'] for t in a.tasks()}
    a.task('1', 'modify', 'project:p', '+ta')
    b.task('1', 'modify', 'priority:H', '+tb')
    b.task('2', 'annotate', '--', 'from b')
    to_json(a)
    if both:
        to_json(b)
    a.gittw('sync')
    b.gittw('sync')
    a.gittw('sync')
    for st in (a, b):
        no_conflict_markers(st)
        one, two = sorted(st.tasks(), key=lambda t: t['id'])
        assert {one['uuid'], two['uuid']} == before
        assert (one['project'], one['priority'], set(one['tags'])) == ('p', 'H', {'ta', 'tb'})
        assert two['description'] == 'second [x] "q"' and two['annotations'][0]['description'] == 'from b'
    told = json.loads(a.gittw('history', '1', '--json').stdout)['changes']
    assert any('project p' in e['changes'] for e in told) and any('priority H' in e['changes'] for e in told)


def test_finished_on_one_and_edited_on_the_other(stations):
    a, b = stations
    a.gittw('sync')
    b.gittw('sync')
    a.task('1', 'done')
    a.task('rc.gc=on', 'count')
    to_json(a)
    b.task('1', 'annotate', '--', 'late note')
    a.gittw('sync')
    b.gittw('sync')
    a.gittw('sync')
    for st in (a, b):
        [t] = st.tasks()
        assert t['status'] == 'completed' and t['annotations'][0]['description'] == 'late note'
        assert len(st.uuids_in('pending.data')) == 0


def test_an_unreadable_line_stops_the_pull_and_loses_nothing(stations):
    a, b = stations
    a.gittw('sync')
    b.gittw('sync')
    a.task('1', 'modify', 'project:p')
    a.gittw('sync')
    p = b.path / 'pending.data'
    p.write_text(p.read_text() + '{"description":"no uuid"}\n')
    mine = p.read_text()
    r = b.gittw('sync', ok=False)
    assert r.returncode and 'no UUID' in r.stderr
    assert p.read_text() == mine


def test_a_group_with_a_json_station(tmp_path):
    import subprocess
    from test_group_sync import Station, tick
    remote = tmp_path / 'dev.git'
    subprocess.run(['git', 'init', '-q', '--bare', '-b', 'main', str(remote)], check=True)
    djp, sam = Station(tmp_path, 'djp', 'yoga'), Station(tmp_path, 'sam', 'attic')
    djp.task('add', 'shared', 'group:dev', 'due:2030-01-01', 'estimate:3h', '+x')
    to_json(djp)
    djp.gittw('group', 'create', 'dev', str(remote), '--yes')
    sam.gittw('group', 'join', 'dev', str(remote), '--yes')
    assert sam.get('shared')['due'] == djp.get('shared')['due']
    show = lambda f: subprocess.run(['git', '-C', str(remote), 'show', f'main:{f}'], capture_output=True, text=True).stdout
    assert show('pending.data').startswith('['), 'the group stays FF4, for members with an older gittw'
    tick()
    sam.mod('shared', 'modify', 'priority:H')
    sam.sync()
    djp.mod('shared', 'modify', 'project:p')
    to_json(djp)
    djp.sync()
    sam.sync()
    for st in (djp, sam):
        t = st.get('shared')
        assert (t['priority'], t['project'], t['tags']) == ('H', 'p', ['x'])
    assert djp.get('shared')['estimate'] == '3h'
    assert (djp.path / 'pending.data').read_text().startswith('{'), "the station's own line keeps its format"
