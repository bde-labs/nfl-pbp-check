from __future__ import annotations

import csv
import re
from collections import Counter, defaultdict
from decimal import Decimal
from .columns import COLUMNS

RANK = {'header': 0, 'keys': 1, 'clock-field-score': 2, 'order': 3}
GAME = re.compile(r'([0-9]{4})_([0-9]{2})_([A-Z0-9]{2,3})_([A-Z0-9]{2,3})')
NUMBER = re.compile(r'[0-9]+(?:\.[0-9]+)?')
UINT = re.compile(r'[0-9]+')


def matches(pattern: str | re.Pattern[str], value: str) -> bool:
    return re.fullmatch(pattern, value) is not None


def integer(value: str) -> int:
    """Convert a validated integer without Python's decimal digit limit."""
    negative = value.startswith("-")
    digits = value[1:] if negative else value
    result = 0
    for start in range(0, len(digits), 9):
        chunk = digits[start:start + 9]
        result = result * (10 ** len(chunk)) + int(chunk)
    return -result if negative else result


def check_rows(header: list[str], rows: list[list[str]], expected: tuple[str, ...] = COLUMNS) -> list[dict]:
    findings: list[dict] = []
    def emit(row: int, check: str, severity: str, message: str) -> None:
        findings.append(dict(row=row, check=check, severity=severity, message=message))
    counts = Counter(header)
    missing = [c for c in expected if c not in counts]
    extra = list(dict.fromkeys(c for c in header if c not in expected))
    duplicates = list(dict.fromkeys(c for c in header if counts[c] > 1))
    for label, values in [('missing columns', missing), ('extra columns', extra), ('duplicate columns', duplicates)]:
        if values:
            emit(1, 'header', 'error', f'{label}: {", ".join(values)}')
    shifted = list(COLUMNS)
    shifted.insert(339, shifted.pop(349))
    if not (missing or extra or duplicates) and header != list(expected) and not (expected == COLUMNS and header == shifted):
        emit(1, 'header', 'warning', 'moved columns: ' + ', '.join(c for i, c in enumerate(header) if c != expected[i]))
    unique = {c: i for i, c in enumerate(header) if counts[c] == 1}
    games: dict[str, list[tuple[int, dict[str, str]]]] = defaultdict(list)
    seen: dict[tuple[str, Decimal], int] = {}
    for n, raw in enumerate(rows, 2):
        if len(raw) != len(header):
            emit(n, 'header', 'error', f'row has {len(raw)} fields; expected {len(header)}')
            continue
        values = raw.copy()
        for i, value in enumerate(values):
            if value.strip() in ('NA', 'NaN'):
                emit(n, 'header', 'warning', f'{header[i]} has missing-value sentinel {value.strip()}')
                values[i] = ''
        d = {c: values[i] for c, i in unique.items()}
        def present(c: str) -> bool: return c in d
        def get(c: str) -> str: return d.get(c, '')
        def error(check: str, msg: str) -> None: emit(n, check, 'error', msg)
        gid = get('game_id')
        gm = GAME.fullmatch(gid) if present('game_id') else None
        if gm and int(gm[2]) < 1: gm = None
        if present('game_id') and not gm: error('keys', f'invalid game_id "{gid}"')
        if present('week') and (not matches(r'[0-9]{1,2}', get('week')) or int(get('week')) < 1 or (gm and int(get('week')) != int(gm[2]))): error('keys', f'invalid or mismatched week "{get("week")}"')
        if present('season') and (not matches(r'[0-9]{4}', get('season')) or (gm and get('season') != gm[1])): error('keys', f'invalid or mismatched season "{get("season")}"')
        for col, idx in [('away_team', 3), ('home_team', 4)]:
            if present(col) and get(col) and gm and get(col) != gm[idx]: error('keys', f'{col} does not match game_id')
        if present('old_game_id') and not matches(r'[0-9]{10}', get('old_game_id')): error('keys', f'invalid old_game_id "{get("old_game_id")}"')
        pid = get('play_id')
        if present('play_id') and not matches(NUMBER, pid): error('keys', f'invalid play_id "{pid}"')
        elif gm and present('play_id'):
            key = (gid, Decimal(pid))
            if key in seen: error('keys', f'duplicate game_id and play_id at rows {seen[key]} and {n}')
            else: seen[key] = n
        if present('play_type') and present('desc') and not get('play_type'):
            desc = get('desc')
            if desc not in ('GAME', 'END GAME') and not matches(r'END QUARTER [1-9]', desc) and not desc.startswith('The game has'):
                emit(n, 'keys', 'warning', 'empty play_type with unexpected desc')
        check = 'clock-field-score'
        time = get('time'); tm = re.fullmatch(r'([0-9]{1,2}):([0-9]{2})', time)
        tval = int(tm[1])*60+int(tm[2]) if tm and int(tm[1]) <= 15 and int(tm[2]) <= 59 and int(tm[1])*60+int(tm[2]) <= 900 else None
        if time and tval is None: error(check, f'invalid time "{time}"')
        qs = get('quarter_seconds_remaining'); qval = integer(qs) if matches(UINT, qs) and integer(qs) <= 900 else None
        if qs and qval is None: error(check, f'invalid quarter_seconds_remaining "{qs}"')
        if tval is not None and qval is not None and tval != qval: error(check, 'time and quarter_seconds_remaining mismatch')
        qtr = get('qtr'); qvalid = matches(r'[1-9]', qtr)
        if qtr and not qvalid: error(check, f'invalid qtr "{qtr}"')
        for col in ('game_seconds_remaining', 'half_seconds_remaining'):
            v = get(col)
            if v and not matches(UINT, v): error(check, f'invalid {col} "{v}"')
            elif v and qvalid and int(qtr) <= 4 and qval is not None:
                q = int(qtr); target = ((4-q) if col.startswith('game') or q >= 3 else (2-q))*900+qval
                if integer(v) != target: error(check, f'{col} mismatch')
        y = get('yardline_100'); yval = integer(y) if matches(UINT, y) and 1 <= integer(y) <= 99 else None
        if y and yval is None: error(check, f'invalid yardline_100 "{y}"')
        field = get('yrdln')
        if field:
            fm = re.fullmatch(r'([A-Z0-9]{2,3}) ([1-9][0-9]?)', field)
            target = None
            game_teams = {gm[3], gm[4]} if gm else ({get('away_team'), get('home_team')} if get('away_team') and get('home_team') else set())
            if field == '50': target = 50
            elif fm and int(fm[2]) <= 50:
                num = int(fm[2])
                if game_teams and fm[1] not in game_teams:
                    error(check, f'yrdln team "{fm[1]}" does not match game teams')
                elif num == 50: target = 50
                elif get('posteam'): target = 100-num if fm[1] == get('posteam') else num
            else: error(check, f'invalid yrdln "{field}"')
            if target is not None and yval is not None and target != yval: error(check, 'yrdln and yardline_100 mismatch')
        for col in ('total_home_score', 'total_away_score'):
            if get(col) and not matches(UINT, get(col)): error('order', f'invalid {col} "{get(col)}"')
        flags = ('first_down_rush', 'first_down_pass', 'first_down_penalty')
        for col in (*flags, 'first_down'):
            v = get(col)
            if v and v not in ('0', '1'):
                if col == 'first_down': error('order', f'invalid first_down "{v}"; first_down is a binary flag (0 or 1, never 2) because first_down_rush, first_down_pass, and first_down_penalty can be 1 together')
                else: error('order', f'invalid {col} "{v}"; expected a binary flag')
        if all(present(c) for c in (*flags, 'first_down')) and all(get(c) in ('', '0', '1') for c in (*flags, 'first_down')):
            any_one = any(get(c) == '1' for c in flags)
            if (get('first_down') and int(get('first_down')) != int(any_one)) or (not get('first_down') and any_one): error('order', 'first_down does not match its sub-flags')
        if gm:
            games[gid].append((n, d))
            if present('order_sequence') and not matches(NUMBER, get('order_sequence')): error('order', f'invalid order_sequence "{get("order_sequence")}"')
    for game_rows in games.values():
        n, final = game_rows[-1]
        scorecols = ('total_home_score', 'total_away_score', 'home_score', 'away_score', 'total', 'result')
        valid = {}
        for col in scorecols:
            if col not in unique: continue
            value = final[col]
            if not matches(r'-?[0-9]+' if col == 'result' else UINT, value): emit(n, 'clock-field-score', 'error', f'invalid final {col} "{value}"')
            else: valid[col] = integer(value)
        for a, b in [('total_home_score', 'home_score'), ('total_away_score', 'away_score')]:
            if a in valid and b in valid and valid[a] != valid[b]: emit(n, 'clock-field-score', 'error', f'{a} does not match {b}')
        if all(c in valid for c in ('result', 'home_score', 'away_score')) and valid['result'] != valid['home_score']-valid['away_score']: emit(n, 'clock-field-score', 'error', 'result does not match scores')
        if all(c in valid for c in ('total', 'home_score', 'away_score')) and valid['total'] != valid['home_score']+valid['away_score']: emit(n, 'clock-field-score', 'error', 'total does not match scores')
        ordered = [(r,d) for r,d in game_rows if matches(NUMBER, d.get('order_sequence', ''))]
        for (a, x), (b, y) in zip(ordered, ordered[1:]):
            if Decimal(y['order_sequence']) < Decimal(x['order_sequence']): emit(b, 'order', 'error', f'order_sequence decreases between rows {a} and {b}')
        def drops(items: list[tuple[int, dict[str, str]]], report: bool) -> bool:
            previous: dict[str, tuple[int, int]] = {}; fallen = False
            for row, data in items:
                for col in ('total_home_score', 'total_away_score'):
                    v = data.get(col, '')
                    if not matches(UINT, v): continue
                    value = integer(v)
                    if col in previous and value < previous[col][1]:
                        fallen = True
                        if report: emit(row, 'order', 'error', f'{col} decreases between rows {previous[col][0]} and {row}')
                    previous[col] = (row, value)
            return fallen
        fallen = drops(sorted(ordered, key=lambda x: (Decimal(x[1]['order_sequence']), x[0])), True)
        by_play = [(r,d) for r,d in game_rows if matches(NUMBER, d.get('play_id', ''))]
        if not fallen and drops(sorted(by_play, key=lambda x: (Decimal(x[1]['play_id']), x[0])), False): emit(game_rows[0][0], 'order', 'info', 'use order_sequence for game order, not play_id')
    findings.sort(key=lambda f: (f['row'], RANK[f['check']]))
    return findings
