import hashlib,json,os
from pathlib import Path
import struct,subprocess,sys,tempfile,unittest
from unittest.mock import patch
from types import SimpleNamespace

from worldaudit.core import (Cancelled,HEADER,SECTOR,MAX_ISSUE_EXAMPLES,AuditReport,Issue,audit_region,audit_world,chunk_position,probe_world_lock)
from worldaudit.labels import CODES,format_report


def make_region(path,entries=(),headers=(),sectors=3,tail=0):
    path.parent.mkdir(parents=True,exist_ok=True)
    data=bytearray(sectors*SECTOR+tail)
    for slot,offset,count in entries:struct.pack_into('>I',data,slot*4,(offset<<8)|count)
    for offset,length,ctype in headers:struct.pack_into('>iB',data,offset*SECTOR,length,ctype)
    path.write_bytes(data)
    return path


def make_world(path):
    path.mkdir(parents=True,exist_ok=True);(path/'level.dat').write_bytes(b'\x1f\x8b'+b'\x00'*18);(path/'region').mkdir();return path


class RegionTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
    def check(self,path,rx=0,rz=0):return audit_region(path,path.name,rx,rz)
    def codes(self,result):return {i.code for i in result.issues}
    def test_valid_header_minimal(self):
        p=make_region(self.root/'r.0.0.mca',[(0,2,1)],[(2,12,2)])
        before=hashlib.sha256(p.read_bytes()).digest();result=self.check(p)
        self.assertEqual(result.issues,[]);self.assertEqual(result.chunks,1);self.assertEqual(result.bytes_read,HEADER+5);self.assertEqual(hashlib.sha256(p.read_bytes()).digest(),before)
    def test_header_truncated(self):
        p=self.root/'r.0.0.mca';p.write_bytes(b'\0'*4096)
        self.assertIn('region_header_truncated',self.codes(self.check(p)))
    def test_region_empty_header(self):
        p=make_region(self.root/'r.0.0.mca',sectors=2)
        self.assertEqual(self.check(p).issues,[])
    def test_invalid_entry_pair(self):
        p=make_region(self.root/'r.0.0.mca',[(0,0,1),(1,3,0)])
        result=self.check(p);self.assertEqual([x.code for x in result.issues].count('invalid_location_entry'),2)
    def test_header_overlap(self):
        p=make_region(self.root/'r.0.0.mca',[(5,1,1)]);self.assertIn('overlaps_header',self.codes(self.check(p)))
    def test_sector_outside_file(self):
        p=make_region(self.root/'r.0.0.mca',[(4,2,2),(5,1000,1)])
        self.assertEqual([i.code for i in self.check(p).issues].count('sector_out_of_bounds'),2)
    def test_sector_overlap(self):
        p=make_region(self.root/'r.0.0.mca',[(0,2,2),(1,3,1)],[(2,12,2),(3,12,2)],sectors=4)
        issue=next(i for i in self.check(p).issues if i.code=='sector_overlap');self.assertEqual((issue.chunk_x,issue.chunk_z),(1,0));self.assertEqual(issue.numbers[:2],(0,0))
    def test_sector_overlap_equal_start(self):
        p=make_region(self.root/'r.0.0.mca',[(0,2,1),(2,2,1)],[(2,10,2)])
        self.assertIn('sector_overlap',self.codes(self.check(p)))
    def test_length_invalid(self):
        for n in (0,-1):
            with self.subTest(length=n):
                p=make_region(self.root/f'r.0.{n}.mca',[(0,2,1)],[(2,n,2)]);self.assertIn('invalid_chunk_length',self.codes(self.check(p)))
    def test_chunk_exceeds_allocated(self):
        p=make_region(self.root/'r.0.0.mca',[(0,2,1)],[(2,4093,2)],sectors=4)
        self.assertIn('chunk_length_exceeds_allocation',self.codes(self.check(p)))
    def test_chunk_length_boundary(self):
        p=make_region(self.root/'r.0.0.mca',[(0,2,1)],[(2,4092,2)])
        self.assertEqual(self.check(p).issues,[])
    def test_unknown_compression_warning(self):
        p=make_region(self.root/'r.0.0.mca',[(0,2,1)],[(2,1,77)])
        self.assertEqual(self.check(p).issues[0].severity,'warning');self.assertIn('unknown_compression_type',self.codes(self.check(p)))
    def test_known_compression(self):
        for code in (1,2,3,4,127):
            p=make_region(self.root/f'r.{code}.0.mca',[(0,2,1)],[(2,3,code)]);self.assertEqual(self.check(p).issues,[])
    def test_external_missing_empty_present_negative_coords(self):
        p=make_region(self.root/'r.-1.-2.mca',[(33,2,1)],[(2,1,130)])
        result=self.check(p,-1,-2);issue=result.issues[0];self.assertEqual(issue.code,'external_chunk_missing');self.assertEqual((issue.chunk_x,issue.chunk_z),(-31,-63))
        external=self.root/'c.-31.-63.mcc';external.write_bytes(b'');self.assertIn('external_chunk_empty',self.codes(self.check(p,-1,-2)))
        external.write_bytes(b'payload');self.assertEqual(self.check(p,-1,-2).issues,[])
    def test_external_nonstandard_stub(self):
        p=make_region(self.root/'r.0.0.mca',[(0,2,1)],[(2,8,130)]);(self.root/'c.0.0.mcc').write_bytes(b'abc')
        self.assertIn('nonstandard_external_stub_length',self.codes(self.check(p)))
    def test_partial_tail(self):
        p=make_region(self.root/'r.0.0.mca',[(0,2,1)],[(2,10,2)],tail=17);self.assertIn('region_partial_trailing_sector',self.codes(self.check(p)))
    def test_read_bound_1024_chunks(self):
        entries=[(i,i+2,1) for i in range(1024)];headers=[(i+2,10,2) for i in range(1024)]
        p=make_region(self.root/'r.0.0.mca',entries,headers,sectors=1026);result=self.check(p)
        self.assertEqual(result.bytes_read,HEADER+1024*5);self.assertEqual(result.chunks,1024);self.assertFalse(result.issues)
    def test_chunk_position(self):self.assertEqual(chunk_position(-2,3,1023),(-33,127))
    def test_region_symlink_skipped(self):
        original=make_region(self.root/'original.mca')
        link=self.root/'r.0.0.mca'
        try:link.symlink_to(original)
        except OSError:self.skipTest('symlink not available')
        self.assertTrue(self.check(link).skipped)
    def test_changed_region_discard_findings(self):
        p=make_region(self.root/'r.0.0.mca',[(0,2,1)],[(2,0,2)])
        original=os.fstat;calls=0
        def modified(fd):
            nonlocal calls;value=original(fd);calls+=1
            if calls==2:return SimpleNamespace(st_dev=value.st_dev,st_ino=value.st_ino,st_size=value.st_size,st_mtime_ns=value.st_mtime_ns+1,st_ctime_ns=value.st_ctime_ns)
            return value
        with patch('worldaudit.core.os.fstat',side_effect=modified):result=self.check(p)
        self.assertTrue(result.skipped);self.assertEqual(self.codes(result),{'region_changed_during_audit'})
    def test_cancel_early(self):
        p=make_region(self.root/'r.0.0.mca')
        with self.assertRaises(Cancelled):audit_region(p,p.name,0,0,lambda:True)


class WorldTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
    def test_valid_world_and_dimensions(self):
        w=make_world(self.root/'private-world');make_region(w/'region/r.0.0.mca');make_region(w/'DIM-1/region/r.-1.4.mca');make_region(w/'dimensions/example/custom/region/r.1.2.mca');make_region(w/'entities/r.0.0.mca')
        before={p.relative_to(w).as_posix():p.read_bytes() for p in w.rglob('*') if p.is_file()};report=audit_world(w)
        self.assertTrue(report.complete);self.assertEqual(report.regions_checked,4);self.assertNotIn(str(w),report.to_json());self.assertNotIn('private-world',report.to_json());self.assertEqual(before,{p.relative_to(w).as_posix():p.read_bytes() for p in w.rglob('*') if p.is_file()})
    def test_metadata_missing_and_regions_missing(self):
        w=self.root/'empty';w.mkdir();report=audit_world(w);self.assertIn('level_dat_missing',report.issue_counts);self.assertIn('overworld_region_missing',report.issue_counts);self.assertIn('no_region_directories',report.issue_counts)
    def test_metadata_truncated(self):
        w=make_world(self.root/'world');(w/'level.dat').write_bytes(b'abc');self.assertIn('level_dat_truncated',audit_world(w).issue_counts)
    def test_metadata_non_gzip(self):
        w=make_world(self.root/'world');(w/'level.dat').write_bytes(b'a'*20);self.assertIn('level_dat_not_gzip',audit_world(w).issue_counts)
    def test_region_limit(self):
        w=make_world(self.root/'world');make_region(w/'region/r.0.0.mca');make_region(w/'region/r.1.0.mca');report=audit_world(w,1)
        self.assertEqual(report.regions_seen,2);self.assertEqual(report.regions_checked,1);self.assertFalse(report.complete);self.assertIn('region_limit_reached',report.issue_counts)
    def test_active_world_skipped_injected(self):
        w=make_world(self.root/'world');make_region(w/'region/r.0.0.mca');report=audit_world(w,lock_probe=lambda _:'active')
        self.assertFalse(report.complete);self.assertEqual(report.regions_checked,0);self.assertEqual(report.bytes_read,0);self.assertIn('active_world_skipped',report.issue_counts)
    def test_unknown_lock_skipped(self):
        w=make_world(self.root/'world');report=audit_world(w,lock_probe=lambda _:'unknown');self.assertIn('world_lock_unverified',report.issue_counts);self.assertFalse(report.complete)
    def test_lock_becomes_active_between_files(self):
        w=make_world(self.root/'world');make_region(w/'region/r.0.0.mca');make_region(w/'region/r.1.0.mca');states=iter(['not_observed','not_observed','active']);report=audit_world(w,lock_probe=lambda _:next(states))
        self.assertEqual(report.regions_checked,1);self.assertFalse(report.complete);self.assertEqual(report.lock_state,'active')
    @unittest.skipIf(os.name=='nt','POSIX record lock fixture')
    def test_real_exclusive_lock_detected(self):
        w=make_world(self.root/'world');lock=w/'session.lock';lock.write_bytes(b'x')
        proc=subprocess.Popen([sys.executable,'-c','import sys,fcntl; f=open(sys.argv[1],"r+b");fcntl.lockf(f,fcntl.LOCK_EX);print("locked",flush=True);sys.stdin.readline()',str(lock)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        try:
            self.assertEqual(proc.stdout.readline().strip(),'locked');self.assertEqual(probe_world_lock(w),'active');self.assertEqual(audit_world(w).bytes_read,0)
        finally:
            proc.communicate('\n',timeout=5)
        self.assertEqual(probe_world_lock(w),'not_observed')
    def test_unexpected_region_filename(self):
        w=make_world(self.root/'world');(w/'region/other.mca').write_bytes(b'a');report=audit_world(w)
        self.assertFalse(report.complete);self.assertIn('unexpected_region_filename',report.issue_counts);self.assertEqual(report.regions_checked,0)
    def test_symlink_dimension_skipped(self):
        w=make_world(self.root/'world');outside=self.root/'outside';make_region(outside/'region/r.0.0.mca')
        try:(w/'DIM7').symlink_to(outside,target_is_directory=True)
        except OSError:self.skipTest('symlink not available')
        report=audit_world(w);self.assertFalse(report.complete);self.assertEqual(report.regions_checked,0);self.assertIn('directory_inaccessible',report.issue_counts)
    def test_issue_example_cap(self):
        report=AuditReport()
        for i in range(MAX_ISSUE_EXAMPLES+5):report.add(Issue('error','x','file'))
        self.assertEqual(len(report.issues),MAX_ISSUE_EXAMPLES);self.assertEqual(report.issue_counts['x'],MAX_ISSUE_EXAMPLES+5);self.assertTrue(json.loads(report.to_json())['issue_examples_truncated'])
    def test_cli_real_fixture(self):
        w=make_world(self.root/'world');make_region(w/'region/r.0.0.mca',[(0,2,1)],[(2,0,2)])
        r=subprocess.run([sys.executable,'-m','worldaudit',str(w),'--json'],capture_output=True,text=True,timeout=10);self.assertEqual(r.returncode,1);self.assertIn('invalid_chunk_length',json.loads(r.stdout)['issue_counts']);self.assertNotIn(str(w),r.stdout)
    def test_report_localized(self):
        w=make_world(self.root/'world');make_region(w/'region/r.0.0.mca',[(0,2,1)],[(2,-1,2)]);report=audit_world(w)
        self.assertTrue(set(report.issue_counts)<=set(CODES));self.assertIn('Длина чанка',format_report(report,'ru'))
    def test_missing_world(self):
        report=audit_world(self.root/'missing');self.assertFalse(report.complete);self.assertIn('world_inaccessible_or_link',report.issue_counts)

if __name__=='__main__':unittest.main()
