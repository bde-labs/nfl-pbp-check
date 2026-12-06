from __future__ import annotations

import csv
import io
import json
import unittest
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch
from nfl_pbp_check import COLUMNS, check_rows
from nfl_pbp_check.__main__ import main

with open('samples/synthetic-valid.csv', encoding='utf-8', newline='') as f:
    SAMPLE = list(csv.reader(f))


def findings(changes=None, header=None, rows=None):
    h = list(COLUMNS) if header is None else header
    rs = [r.copy() for r in (SAMPLE[1:] if rows is None else rows)]
    for row, fields in (changes or {}).items():
        for key, value in fields.items(): rs[row-2][COLUMNS.index(key)] = value
    return check_rows(h, rs)


def cli(args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err): code = main(args)
    return code, out.getvalue(), err.getvalue()


class CheckerTests(unittest.TestCase):
    def has(self, fs, check, text, severity='error'):
        self.assertTrue(any(f['check'] == check and f['severity'] == severity and text in f['message'] for f in fs), fs)

    def test_valid_dictionary_order_passes_cleanly(self): self.assertEqual(findings(), [])
    def test_valid_2026_shifted_order_passes_without_warning(self):
        h=list(COLUMNS); h.insert(339,h.pop(349)); rows=[[r[COLUMNS.index(c)] for c in h] for r in SAMPLE[1:]]
        self.assertEqual(findings(header=h, rows=rows), [])
    def test_header_other_column_order_warns_with_moved_names(self):
        h=list(COLUMNS); h[0],h[1]=h[1],h[0]
        fs=findings(header=h); self.has(fs, 'header', 'game_id', 'warning'); self.has(fs, 'header', 'play_id', 'warning')
    def test_header_missing_column_errors(self): self.has(check_rows(list(COLUMNS[1:]), []), 'header', 'play_id')
    def test_header_extra_column_errors(self): self.has(check_rows(list(COLUMNS)+['extra'], []), 'header', 'extra')
    def test_header_repeated_column_errors(self): self.has(check_rows(list(COLUMNS)+['play_id'], []), 'header', 'duplicate')
    def test_header_utf8_bom_errors(self):
        h=list(COLUMNS); h[0]='\ufeff'+h[0]; self.has(check_rows(h, []), 'header', 'missing')
    def test_header_ragged_row_width_errors_and_skips_row_checks(self):
        fs=check_rows(list(COLUMNS), [['NA']]); self.assertEqual(len(fs), 1); self.has(fs, 'header', 'fields')
    def test_header_na_and_nan_cells_warn_and_normalize_empty(self):
        fs=findings({3:{'play_type':'NA','desc':'NaN'}}); self.has(fs,'header','NA','warning'); self.has(fs,'header','NaN','warning'); self.has(fs,'keys','empty play_type','warning')
    def test_keys_invalid_game_id_and_zero_week_errors(self):
        for game_id in ('invalid', '2026_00_AAA_BBB'):
            self.has(findings({2:{'game_id':game_id}}),'keys','game_id')
    def test_keys_week_season_team_and_old_game_id_rules(self):
        fs=findings({2:dict(week='2',season='2025',away_team='XXX',home_team='YYY',old_game_id='1')})
        for c in ('week','season','away_team','home_team','old_game_id'): self.has(fs,'keys',c)
        self.assertEqual(findings({2:dict(week='1', game_date='2026-09-01', old_game_id='2026090201')}), [])
    def test_keys_duplicate_game_id_play_id_names_both_rows(self):
        self.has(findings({2:{'play_id':'40'},3:{'play_id':'40.0'}}),'keys','rows 2 and 3')
    def test_keys_empty_play_type_allowlist(self):
        for desc in ('GAME', 'END GAME', 'END QUARTER 1', 'The game has resumed.'):
            self.assertEqual(findings({3:{'play_type':'','desc':desc}}), [])
        self.has(findings({3:{'play_type':'','desc':'Other'}}),'keys','empty play_type','warning')
    def test_clock_time_and_quarter_half_game_seconds_identities(self):
        cases = [
            (dict(time='1:00', quarter_seconds_remaining='59'), ['time and quarter_seconds_remaining mismatch']),
            (dict(time='15:01'), ['invalid time "15:01"']),
            (dict(time='0:60'), ['invalid time "0:60"']),
        ]
        for q in range(1, 5):
            cases.append((dict(qtr=str(q), quarter_seconds_remaining='0', time='0:00',
                               game_seconds_remaining='9999', half_seconds_remaining='9999'),
                          ['game_seconds_remaining mismatch', 'half_seconds_remaining mismatch']))
        for changes, messages in cases:
            fs=findings({2:changes})
            self.assertEqual([f['message'] for f in fs if f['check']=='clock-field-score'], messages)
        self.assertEqual(findings({2:dict(time='0:00',quarter_seconds_remaining='0',qtr='5',game_seconds_remaining='0')}), [])
        huge = '9' * 5000
        fs=findings({2:dict(quarter_seconds_remaining=huge, yardline_100=huge,
                            game_seconds_remaining=huge, half_seconds_remaining=huge, qtr='1')})
        self.assertEqual([f['message'].split(' "')[0] for f in fs if f['check']=='clock-field-score'],
                         ['invalid quarter_seconds_remaining', 'invalid yardline_100'])
        fs=findings({2:dict(quarter_seconds_remaining='0', time='0:00', qtr='1',
                            game_seconds_remaining=huge, half_seconds_remaining=huge)})
        self.assertEqual([f['message'] for f in fs if f['check']=='clock-field-score'],
                         ['game_seconds_remaining mismatch', 'half_seconds_remaining mismatch'])
        fs=findings({7:dict(total_home_score=huge, home_score=huge, result=huge, total=huge)})
        self.has(fs, 'clock-field-score', 'result does not match scores')
        self.has(findings({6:{'total_home_score':huge}}), 'order', 'decreases')
        rows=[r.copy() for r in SAMPLE]
        rows[1][COLUMNS.index('quarter_seconds_remaining')]=huge
        data=io.StringIO(); csv.writer(data).writerows(rows)
        with patch('builtins.open', return_value=io.StringIO(data.getvalue())):
            code,out,err=cli(['long.csv'])
        self.assertEqual(code, 1); self.assertIn('invalid quarter_seconds_remaining', out)
    def test_field_position_yrdln_and_yardline_100_rules(self):
        for field, team, yard in [('AAA 20','AAA','80'), ('BBB 20','AAA','20'),
                                  ('50','AAA','50'), ('AAA 50','AAA','50'), ('AAA 20','','10')]:
            self.assertEqual(findings({2:dict(yrdln=field,posteam=team,yardline_100=yard)}), [])
        for changes, messages in [
            (dict(yrdln='AAA 20',posteam='AAA',yardline_100='20'), ['yrdln and yardline_100 mismatch']),
            (dict(yrdln='ZZZ 20',posteam='AAA',yardline_100='20'), ['yrdln team "ZZZ" does not match game teams']),
            (dict(yrdln='ZZZ 50',posteam='AAA',yardline_100='50'), ['yrdln team "ZZZ" does not match game teams']),
            (dict(yrdln='bad',yardline_100='100'), ['invalid yardline_100 "100"', 'invalid yrdln "bad"']),
            (dict(yrdln='',yardline_100='0'), ['invalid yardline_100 "0"']),
        ]:
            fs=findings({2:changes})
            self.assertEqual([f['message'] for f in fs if f['check']=='clock-field-score'], messages)
    def test_final_row_score_result_and_total_identities(self):
        fs=findings({7:dict(total_home_score='8',total_away_score='4',result='0',total='0')})
        for c in ('total_home_score','total_away_score','result','total'): self.has(fs,'clock-field-score',c)
        self.assertEqual(findings({13:{'result':'-4'}}), [])
        self.has(findings({13:{'result':'4'}}), 'clock-field-score', 'result does not match scores')
    def test_order_out_of_order_order_sequence_names_both_rows(self): self.has(findings({3:{'order_sequence':'0'}}),'order','rows 2 and 3')
    def test_order_falling_running_score_including_across_empty_cell(self):
        fs=findings({3:{'total_home_score':''},4:{'total_home_score':'3'},5:{'total_away_score':'x'}})
        self.has(fs,'order','rows 2 and 4'); self.has(fs,'order','invalid total_away_score')
    def test_order_play_id_sort_trap_emits_info_on_first_game_row(self):
        fs=findings({2:{'play_id':'9','total_home_score':'0'},3:{'play_id':'1','total_home_score':'7'}})
        self.has(fs,'order','use order_sequence','info'); self.assertEqual([f['row'] for f in fs if f['severity']=='info'], [2])
    def test_order_first_down_binary_flag_and_never_two(self):
        for value in ('2','0',''):
            fs=findings({3:{'first_down':value}}); self.has(fs,'order','first_down')
            if value == '2': self.has(fs,'order','can be 1 together')
        self.assertEqual(findings(), [])
    def test_cli_exit_0_text_and_json_on_committed_valid_sample(self):
        code,out,_=cli(['samples/synthetic-valid.csv']); self.assertEqual((code,out),(0,'summary: files=1 errors=0 warnings=0 info=0\n'))
        code,out,_=cli(['--json','samples/synthetic-valid.csv']); self.assertEqual(code,0); self.assertEqual(json.loads(out), {'files':['samples/synthetic-valid.csv'], 'findings':[], 'summary':{'files':1,'errors':0,'warnings':0,'info':0}})
        rows=[r.copy() for r in SAMPLE]
        rows[2][COLUMNS.index('desc')]='x' * 200000
        data=io.StringIO(); csv.writer(data).writerows(rows)
        with patch('builtins.open', return_value=io.StringIO(data.getvalue())):
            code,out,err=cli(['long.csv'])
        self.assertEqual((code,out,err),(0,'summary: files=1 errors=0 warnings=0 info=0\n',''))
    def test_cli_exit_1_on_committed_invalid_sample(self):
        code,out,_=cli(['samples/synthetic-invalid.csv']); self.assertEqual(code,1); self.assertEqual(out, 'samples/synthetic-invalid.csv:4 order error: invalid first_down "2"; first_down is a binary flag (0 or 1, never 2) because first_down_rush, first_down_pass, and first_down_penalty can be 1 together\nsummary: files=1 errors=1 warnings=0 info=0\n')
    def test_cli_exit_2_missing_args_and_bad_options(self):
        for args in ([],['--columns'],['--unknown']):
            code,out,err=cli(args); self.assertEqual((code,out),(2,'')); self.assertTrue(err)
    def test_cli_exit_2_columns_valid_and_invalid_fixtures(self):
        self.assertEqual(cli(['--columns','samples/columns-valid.txt','samples/synthetic-valid.csv'])[0],0)
        for path in ('samples/columns-invalid.txt','samples/missing.txt',''):
            code,out,err=cli(['--columns',path,'samples/synthetic-valid.csv']); self.assertEqual((code,out),(2,'')); self.assertTrue(err)
    def test_cli_exit_2_unreadable_blank_and_headerless_files_no_partial_stdout(self):
        for args in (['samples/empty-no-header.csv'],['samples/does-not-exist.csv'],['samples/synthetic-valid.csv','samples/does-not-exist.csv']):
            code,out,err=cli(args); self.assertEqual((code,out),(2,'')); self.assertTrue(err)
        with patch('builtins.open', return_value=io.StringIO('\n')):
            code,out,err=cli(['blank.csv']); self.assertEqual((code,out),(2,'')); self.assertTrue(err)
    def test_cli_exit_3_on_unexpected_internal_error(self):
        with patch('nfl_pbp_check.__main__.run', side_effect=RuntimeError('failure')): self.assertEqual(cli([])[0],3)
