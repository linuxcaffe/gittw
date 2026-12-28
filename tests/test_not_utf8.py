"""Task data that isn't valid UTF-8: task saves an emoji it gets as \\ud83c\\udf89 from a hook as two
surrogates of three bytes each. It stopped every sync on s5 (2026-12-28)."""
import json

from test_sync import U1, U2, gittw, stations  # noqa: F401

BAD = b'\xed\xa0\xbc\xed\xbe\x89'


def garble(st, desc):
    """Put the garbled emoji in the task called desc, and in the message of its commit."""
    f = st.path / 'pending.data'
    f.write_bytes(f.read_bytes().replace(desc.encode(), desc.encode() + b' ' + BAD))
    msg = st.path.parent / 'msg'
    msg.write_bytes(b'task: ' + desc.encode() + b' ' + BAD + b'\n')
    st.git('add', '-A')
    st.git('-c', 'i18n.commitEncoding=utf-8', 'commit', '-q', '-F', str(msg))


def test_a_garbled_emoji_does_not_stop_a_sync(stations):
    a, b = stations
    b.task('add', 'party')
    garble(b, 'party')
    a.task('add', 'from a')
    a.gittw('sync')
    b.gittw('sync')
    a.gittw('sync')
    for st in (a, b):
        data = (st.path / 'pending.data').read_bytes()
        assert data.count(BAD) == 1 and b'from a' in data, 'kept byte for byte'
        assert b'<<<<<<<' not in data


def test_a_garbled_task_changed_on_both_stations_merges_by_field(stations):
    a, b = stations
    b.task('add', 'party')
    garble(b, 'party')
    b.gittw('sync')
    a.gittw('sync')
    for st, field in ((a, b'project:"p"'), (b, b'priority:"H"')):       # by hand: task would clean the text
        f = st.path / 'pending.data'
        lines = f.read_bytes().split(b'\n')
        f.write_bytes(b'\n'.join(l.replace(b' status:', b' ' + field + b' status:') if BAD in l else l for l in lines))
    a.gittw('sync')
    b.gittw('sync')
    [line] = [l for l in (b.path / 'pending.data').read_bytes().split(b'\n') if BAD in l]
    assert b'project:"p"' in line and b'priority:"H"' in line


def test_json_lines_keep_the_bytes(tmp_path):
    f = tmp_path / 'pending.data'
    raw = b'{"description":"party ' + BAD + b'","status":"pending","uuid":"' + U1.encode() + b'"}\n'
    f.write_bytes(raw)
    lines = gittw._read_lines(f)
    other = [f'{{"description":"x","status":"pending","uuid":"{U2}"}}']
    out, _ = gittw.merge_data([], lines, other)
    gittw._write_lines(f, out)
    assert f.read_bytes().startswith(raw) and U2.encode() in f.read_bytes()


def test_history_and_news_can_be_read_with_one(stations):
    a, b = stations
    a.gittw('news')
    b.task('add', 'party')
    garble(b, 'party')
    b.gittw('sync')
    a.gittw('sync')
    for _ in range(2):                                                  # the second time from the cache
        assert 'party' in a.gittw('history').stdout
        json.loads(a.gittw('history', '--json').stdout)
    json.loads(a.gittw('news', '--json').stdout)
