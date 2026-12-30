import json,random,subprocess,sys,tempfile,unittest
from datetime import date,datetime,timedelta,timezone
from pathlib import Path
from crondesk.core import (Cancelled,export_new,find_next,load_zone,parse_cron,parse_start,wall_instants)
from crondesk.labels import describe,result_text


class Syntax(unittest.TestCase):
    def test_numeric_lists_ranges_steps_and_names(self):
        c=parse_cron('*/15 8-18/2 1,15 JAN,MAR MON-FRI');self.assertEqual(c.minute.values,(0,15,30,45));self.assertEqual(c.hour.values,(8,10,12,14,16,18));self.assertEqual(c.day_of_month.values,(1,15));self.assertEqual(c.month.values,(1,3));self.assertEqual(c.day_of_week.values,(1,2,3,4,5))
    def test_sunday_0_and_7(self):
        for exp in ('0 0 * * 0','0 0 * * 7','0 0 * * sun','0 0 * * 0,7'):
            self.assertEqual(parse_cron(exp).day_of_week.values,(0,))
    def test_invalid_syntax(self):
        for expr in ('@daily','0 0 * * * command','0 0 0 * * *','60 0 * * *','0 24 * * *','0 0 0 * *','0 0 * 13 *','0 0 * * 8','*/0 0 * * *','1/2 0 * * *','5-2 0 * * *','0 0 L * *','0 0 * * MON-SUN','0 0 * * ?','0 0 * * MON#1','0, 0 * * *','*,1 0 * * *'):
            with self.subTest(expr=expr),self.assertRaises(ValueError):parse_cron(expr)
    def test_dom_dow_or(self):
        c=parse_cron('0 9 15 * MON');self.assertEqual(c.day_rule,'or_if_both_restricted');self.assertTrue(c.date_matches(date(2024,1,1)));self.assertTrue(c.date_matches(date(2024,2,15)));self.assertFalse(c.date_matches(date(2024,1,2)))
    def test_dom_dow_and_with_star(self):
        c=parse_cron('0 9 15 * *');self.assertEqual(c.day_rule,'and_if_either_starts_star');self.assertTrue(c.date_matches(date(2024,1,15)));self.assertFalse(c.date_matches(date(2024,1,1)))
    def test_star_step_is_and(self):
        c=parse_cron('0 9 */2 * MON');self.assertEqual(c.day_rule,'and_if_either_starts_star');self.assertTrue(c.date_matches(date(2024,1,1)));self.assertFalse(c.date_matches(date(2024,1,8)));self.assertFalse(c.date_matches(date(2024,1,3)))
    def test_explicit_full_range_is_syntactically_restricted(self):
        c=parse_cron('0 9 1-31 * MON');self.assertEqual(c.day_rule,'or_if_both_restricted');self.assertTrue(c.date_matches(date(2024,1,2)))
    def test_month_always_required(self):self.assertFalse(parse_cron('0 9 15 JAN MON').date_matches(date(2024,2,15)))
    def test_describe(self):self.assertIn('Every hour',describe(parse_cron('0,30 * * * *'),'en'));self.assertIn('ИЛИ',describe(parse_cron('0 9 15 * MON'),'ru'))


class TimeTests(unittest.TestCase):
    def zone(self,name):
        try:return load_zone(name)
        except ValueError:self.skipTest('IANA zone data unavailable: '+name)
    def test_utc_strict_next_and_inclusive(self):
        z=self.zone('UTC');c=parse_cron('* * * * *');a=parse_start('2024-01-01T12:00:00Z',z)
        strict=find_next(c,z,a,2,1);inclusive=find_next(c,z,a,2,1,True)
        self.assertEqual(strict.occurrences[0].utc,'2024-01-01T12:01:00+00:00');self.assertEqual(inclusive.occurrences[0].utc,'2024-01-01T12:00:00+00:00');self.assertLess(strict.examined_dates,6)
    def test_seconds_start_after(self):
        z=self.zone('UTC');c=parse_cron('* * * * *');r=find_next(c,z,parse_start('2024-01-01T12:00:30Z',z),1,1,True);self.assertEqual(r.occurrences[0].utc,'2024-01-01T12:01:00+00:00')
    def test_aware_start_other_offset(self):
        z=self.zone('Europe/Berlin');r=find_next(parse_cron('0 9 * * *'),z,parse_start('2024-01-01T00:00:00-05:00',z),1,2)
        self.assertEqual(r.start_local,'2024-01-01T06:00:00+01:00');self.assertEqual(r.occurrences[0].utc,'2024-01-01T08:00:00+00:00')
    def test_ambiguous_start_requires_fold(self):
        z=self.zone('America/New_York')
        with self.assertRaises(ValueError):parse_start('2024-11-03T01:30:00',z)
        a=parse_start('2024-11-03T01:30:00',z,0);b=parse_start('2024-11-03T01:30:00',z,1);self.assertEqual(b-a,timedelta(hours=1))
    def test_nonexistent_start_rejected(self):
        z=self.zone('America/New_York')
        with self.assertRaises(ValueError):parse_start('2024-03-10T02:30:00',z)
    def test_explicit_offset_reject_fold(self):
        z=self.zone('UTC')
        with self.assertRaises(ValueError):parse_start('2024-01-01T00:00:00Z',z,0)
    def test_invalid_start(self):
        z=self.zone('UTC')
        for value in ('2024-01-01','2024-02-30T00:00','2024-01-01T25:00','bad'):
            with self.assertRaises(ValueError):parse_start(value,z)
    def test_zone_validation(self):
        for value in ('../etc/passwd','/etc/passwd','Bad/ImaginaryZone',''):
            with self.assertRaises(ValueError):load_zone(value)
    def test_dst_spring_skip(self):
        z=self.zone('America/New_York');c=parse_cron('30 2 * * *');r=find_next(c,z,parse_start('2024-03-09T00:00:00-05:00',z),3,5)
        self.assertEqual([o.local[:10] for o in r.occurrences],['2024-03-09','2024-03-11','2024-03-12']);self.assertGreaterEqual(r.skipped_wall_minutes_checked,1)
    def test_dst_fall_repeat_order(self):
        z=self.zone('America/New_York');c=parse_cron('30 1 * * *');r=find_next(c,z,parse_start('2024-11-03T00:00:00-04:00',z),3,5)
        self.assertEqual([o.utc for o in r.occurrences[:2]],['2024-11-03T05:30:00+00:00','2024-11-03T06:30:00+00:00']);self.assertEqual([o.fold for o in r.occurrences[:2]],[0,1]);self.assertTrue(all(o.ambiguous_wall_time for o in r.occurrences[:2]))
    def test_only_second_fold_after_start(self):
        z=self.zone('America/New_York');c=parse_cron('30 1 * * *');r=find_next(c,z,parse_start('2024-11-03T01:45:00-04:00',z),1,2);self.assertEqual(r.occurrences[0].fold,1)
    def test_thirty_minute_fold(self):
        z=self.zone('Australia/Lord_Howe');instants=wall_instants(datetime(2024,4,7,1,45),z);self.assertEqual(len(instants),2);self.assertEqual(instants[1][0]-instants[0][0],timedelta(minutes=30))
    def test_historical_seconds_offset(self):
        z=self.zone('Europe/Paris');r=find_next(parse_cron('0 12 * * *'),z,parse_start('1900-01-01T00:00:00',z),1,2)
        self.assertEqual(r.occurrences[0].local[:19],'1900-01-01T12:00:00');self.assertEqual(datetime.fromisoformat(r.occurrences[0].utc).astimezone(z).replace(tzinfo=None),datetime(1900,1,1,12))
    def test_skipped_whole_day(self):
        z=self.zone('Pacific/Apia');r=find_next(parse_cron('0 12 * * *'),z,parse_start('2011-12-29T00:00:00-10:00',z),3,5);self.assertNotIn('2011-12-30',[o.local[:10] for o in r.occurrences])
    def test_horizon_exhausted(self):
        z=self.zone('UTC');r=find_next(parse_cron('0 0 31 FEB *'),z,parse_start('2024-01-01T00:00:00Z',z),3,366);self.assertTrue(r.search_exhausted);self.assertEqual(r.occurrences,())
    def test_leap_year_across_century(self):
        z=self.zone('UTC');r=find_next(parse_cron('0 0 29 FEB *'),z,parse_start('2099-03-01T00:00:00Z',z),1,2500);self.assertEqual(r.occurrences[0].local[:10],'2104-02-29')
    def test_horizon_boundary_inclusive(self):
        z=self.zone('UTC');r=find_next(parse_cron('0 0 * * *'),z,parse_start('2024-01-01T00:00:00Z',z),2,1);self.assertEqual(len(r.occurrences),1);self.assertEqual(r.occurrences[0].utc,'2024-01-02T00:00:00+00:00');self.assertTrue(r.search_exhausted)
    def test_max_date_no_overflow(self):
        z=self.zone('UTC');r=find_next(parse_cron('* * * * *'),z,parse_start('9999-12-31T23:59:00Z',z),1,10);self.assertTrue(r.search_exhausted)
    def test_cancel_before_search(self):
        z=self.zone('UTC');
        with self.assertRaises(Cancelled):find_next(parse_cron('* * * * *'),z,parse_start('2024-01-01T00:00:00Z',z),cancelled=lambda:True)
    def test_search_bounds(self):
        z=self.zone('UTC');c=parse_cron('* * * * *');start=parse_start('2024-01-01T00:00:00Z',z)
        for count,horizon in [(0,1),(1001,1),(1,0),(1,3661)]:
            with self.assertRaises(ValueError):find_next(c,z,start,count,horizon)
    def test_modern_differential_utc_minute_scan(self):
        z=self.zone('America/New_York');rng=random.Random(44)
        for _ in range(12):
            minute=rng.randrange(60);hour=rng.randrange(24);expr=f'{minute} {hour} * * *';c=parse_cron(expr);start=parse_start('2024-11-01T00:00:00Z',z);horizon=5;limit=start+timedelta(days=horizon);expected=[];current=start+timedelta(minutes=1)
            while current<=limit:
                local=current.astimezone(z)
                if local.minute==minute and local.hour==hour:expected.append(current.isoformat())
                current+=timedelta(minutes=1)
            actual=find_next(c,z,start,100,horizon);self.assertEqual([o.utc for o in actual.occurrences],expected)


class ExportCli(unittest.TestCase):
    def test_export_new_no_overwrite(self):
        z=load_zone('UTC');r=find_next(parse_cron('0 0 * * *'),z,parse_start('2024-01-01T00:00:00Z',z),1,2)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'result.json';export_new(path,r);original=path.read_bytes()
            with self.assertRaises(FileExistsError):export_new(path,r)
            self.assertEqual(path.read_bytes(),original);self.assertEqual(json.loads(original)['occurrences'][0]['utc'],'2024-01-02T00:00:00+00:00')
    def test_cli_actual(self):
        r=subprocess.run([sys.executable,'-m','crondesk','next','0 9 * * MON-FRI','--tz','UTC','--start','2024-01-05T10:00:00Z','--count','1','--json'],capture_output=True,text=True,timeout=10);self.assertEqual(r.returncode,0);self.assertEqual(json.loads(r.stdout)['occurrences'][0]['utc'],'2024-01-08T09:00:00+00:00')
    def test_cli_explain_invalid(self):
        r=subprocess.run([sys.executable,'-m','crondesk','explain','0 0 * * * command'],capture_output=True,text=True,timeout=5);self.assertEqual(r.returncode,2)
    def test_result_caveat(self):
        z=load_zone('UTC');r=find_next(parse_cron('* * * * *'),z,parse_start('2024-01-01T00:00:00Z',z),1,1);self.assertIn('Реальное поведение cron',result_text(r,'ru'));self.assertIn('no task scheduled',r.data()['note'])

if __name__=='__main__':unittest.main()
