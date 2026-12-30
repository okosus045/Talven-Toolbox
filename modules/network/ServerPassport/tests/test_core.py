import base64
import hashlib
import json
from pathlib import Path
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from serverpassport.core import (Cancelled,Change,Comparison,Endpoint,Observation,Snapshot,_status_line,capture,compare,https_probe,load_snapshot,normalize_host,parse_endpoint,parse_keyscan,public_ip,resolve_host,save_snapshot,ssh_probe,ssh_keyscan_executable,validate_endpoints)
from serverpassport.gui import parse_lines
from serverpassport.labels import snapshot_text,comparison_text

STAMP='2026-01-02T03:04:05+00:00'
HOST='example.com'
# These are ordinary public-address examples used solely in mocked fixtures.
PUBLIC='8.8.8.8';PUBLIC2='1.1.1.1'

def key_blob(algorithm,*fields):
    parts=[algorithm.encode(),*fields]
    return base64.b64encode(b''.join(len(p).to_bytes(4,'big')+p for p in parts)).decode()

def observed_key(marker):
    blob=key_blob('ssh-ed25519',bytes([marker])*32)
    return parse_keyscan(f'host ssh-ed25519 {blob}')[0]


def snap(*observations):return Snapshot(STAMP,tuple(observations))

def obs(alias='site',kind='https',host=HOST,addresses=(PUBLIC,),state='https_response',fp='a'*64,http=200,keys=(),expiry=STAMP):
    return Observation(Endpoint(alias,kind,host,{'https':443,'ssh':22,'dns':0}[kind]),'resolved',addresses,state,fp if kind=='https' else None,expiry if kind=='https' else None,http if kind=='https' else None,keys,addresses[0] if addresses and kind!='dns' else None)


class Validation(unittest.TestCase):
    def test_domain_and_idn(self):
        self.assertEqual(normalize_host(' EXAMPLE.com. '),HOST);self.assertEqual(normalize_host('пример.рф'),'xn--e1afmkfd.xn--p1ai')
    def test_reserved_and_private_ip_blocked(self):
        for address in ['127.0.0.1','10.0.0.1','192.168.1.1','169.254.169.254','::1','fe80::1','224.0.0.1','0.0.0.0','::ffff:127.0.0.1','192.0.2.1','fc00::1','fec0::1','8.8.8.8%bad']:
            self.assertFalse(public_ip(address));
            with self.assertRaises(ValueError):normalize_host(address)
    def test_host_invalid_input(self):
        for value in ['https://example.com','user@host.com','--help','x;ls','localhost','host.local','foo\n.example','1','x..com']:
            with self.subTest(value=value),self.assertRaises(ValueError):normalize_host(value)
    def test_endpoint_parse(self):
        self.assertEqual(parse_endpoint('https','web=example.com:8443'),Endpoint('web','https',HOST,8443));self.assertEqual(parse_endpoint('dns','domain=example.com').port,0)
        self.assertEqual(parse_endpoint('ssh','node=[2606:4700:4700::1111]:2222').port,2222)
    def test_ports_and_aliases(self):
        for value in ['a=example.com:0','a=example.com:65536','a=example.com:http','a=example.com:-22','bad name=example.com','--bad=example.com']:
            with self.assertRaises(ValueError):parse_endpoint('ssh',value)
    def test_duplicate_aliases(self):
        with self.assertRaises(ValueError):validate_endpoints([Endpoint('a','ssh',HOST,22),Endpoint('a','https',HOST,443)])
    def test_count_bound(self):
        with self.assertRaises(ValueError):validate_endpoints([Endpoint(f'a{i}','ssh',HOST,22) for i in range(13)])
    def test_gui_parse_lines(self):
        self.assertEqual(parse_lines('# comment\nhttps web=example.com:443\nssh node=example.org')[1].alias,'node')
        with self.assertRaises(ValueError):parse_lines('# comment')


class Probes(unittest.TestCase):
    @patch('serverpassport.core.run_command')
    def test_mixed_dns_only_public(self,r):
        r.return_value=subprocess.CompletedProcess([],0,json.dumps({'addresses':[PUBLIC,'127.0.0.1']}),'')
        self.assertEqual(resolve_host(HOST,2),('resolved_partial_non_public',(PUBLIC,)))
    @patch('serverpassport.core.run_command')
    def test_private_dns_blocked(self,r):
        r.return_value=subprocess.CompletedProcess([],0,'{"addresses":["192.168.0.1"]}','')
        self.assertEqual(resolve_host(HOST,2),('non_public_blocked',()))
    @patch('serverpassport.core.run_command',return_value=None)
    def test_dns_timeout(self,*_):self.assertEqual(resolve_host(HOST,2),('dns_unknown',()))
    def test_literal_no_dns(self):
        with patch('serverpassport.core.run_command') as run:self.assertEqual(resolve_host(PUBLIC,2),('literal_ip',(PUBLIC,)));run.assert_not_called()
    def test_actual_status_line_local_socket(self):
        left,right=socket.socketpair()
        try:right.sendall(b'HTTP/1.1 503 Service Unavailable\r\n');self.assertEqual(_status_line(left,time.monotonic()+1),503)
        finally:left.close();right.close()
    @patch('serverpassport.core.socket.create_connection')
    @patch('serverpassport.core.ssl.create_default_context')
    def test_verified_tls_observation(self,ctx,connection):
        tls=ctx.return_value.wrap_socket.return_value.__enter__.return_value
        tls.getpeercert.side_effect=[b'synthetic-certificate',{'notAfter':'Jan 1 00:00:00 2030 GMT'}]
        tls.recv.return_value=b'HTTP/1.1 403 Forbidden\r\n'
        e=Endpoint('web','https',HOST,8443)
        state,fp,exp,status=https_probe(e,(PUBLIC,PUBLIC2),2)
        self.assertEqual(state,'https_response');self.assertEqual(status,403);self.assertEqual(fp,hashlib.sha256(b'synthetic-certificate').hexdigest());self.assertEqual(exp,'2030-01-01T00:00:00+00:00')
        connection.assert_called_once();self.assertEqual(connection.call_args.args[0],(PUBLIC,8443));self.assertIn(b'Host: example.com:8443',tls.sendall.call_args.args[0]);ctx.return_value.wrap_socket.assert_called_once_with(connection.return_value.__enter__.return_value,server_hostname=HOST)
    @patch('serverpassport.core.socket.create_connection')
    @patch('serverpassport.core.ssl.create_default_context')
    def test_tls_rejected_not_bypassed(self,ctx,conn):
        ctx.return_value.wrap_socket.side_effect=ssl.SSLCertVerificationError('invalid cert')
        self.assertEqual(https_probe(Endpoint('a','https',HOST,443),(PUBLIC,),1),('tls_certificate_rejected',None,None,None));ctx.assert_called_once_with()
    def test_private_target_never_connects(self):
        with patch('serverpassport.core.socket.create_connection') as con:
            self.assertEqual(https_probe(Endpoint('a','https',HOST,443),('127.0.0.1',),1)[0],'no_public_address');con.assert_not_called()
    def test_ssh_key_parser(self):
        blob=key_blob('ssh-ed25519',bytes(range(32)));out=f'# banner\n[8.8.8.8]:22 ssh-ed25519 {blob}\n[8.8.8.8]:22 ssh-ed25519 {blob}\nmalformed\nnode ssh-rsa {blob}'
        wanted='ssh-ed25519 SHA256:'+base64.b64encode(hashlib.sha256(base64.b64decode(blob)).digest()).decode().rstrip('=')
        self.assertEqual(parse_keyscan(out),(wanted,));self.assertEqual(parse_keyscan('x ssh-ed25519 '+key_blob('ssh-ed25519',b'short')),())
    @patch('serverpassport.core.run_command')
    def test_ssh_observation_no_login(self,r):
        r.return_value=subprocess.CompletedProcess([],0,'node ssh-ed25519 '+key_blob('ssh-ed25519',b'x'*32),'')
        state,keys=ssh_probe(Endpoint('node','ssh',HOST,2222),(PUBLIC,),3)
        self.assertEqual(state,'ssh_keys_observed_unverified');self.assertEqual(len(keys),1)
        args=r.call_args.args[0];self.assertEqual(args[0],ssh_keyscan_executable());self.assertEqual(args[-1],PUBLIC);self.assertIn('2222',args);self.assertNotIn('root',args);self.assertNotIn('StrictHostKeyChecking',args)
    def test_windows_ssh_absolute_path(self):
        with patch('serverpassport.core.windows_system_directory',return_value=r'D:\Windows\System32'):
            self.assertEqual(ssh_keyscan_executable(windows=True),r'D:\Windows\System32\OpenSSH\ssh-keyscan.exe')
        with patch('serverpassport.core.windows_system_directory',return_value=None):
            self.assertIsNone(ssh_keyscan_executable(windows=True))
    @patch('serverpassport.core.run_command')
    def test_ssh_private_blocked(self,r):self.assertEqual(ssh_probe(Endpoint('x','ssh',HOST,22),('127.0.0.1',),1),('no_public_address',()));r.assert_not_called()
    def test_no_nonpublic_probe_even_bad_resolver(self):
        s=capture([Endpoint('a','https',HOST,443)],resolver=lambda *_:('resolved',('127.0.0.1',)),tls=lambda *_:self.fail('No connection allowed'))
        self.assertEqual(s.observations[0].probe_state,'no_public_address')
    def test_cancel_between_dns_and_tls(self):
        stopped=False
        def resolve(*_):
            nonlocal stopped;stopped=True;return 'resolved',(PUBLIC,)
        with self.assertRaises(Cancelled):capture([Endpoint('a','https',HOST,443)],resolver=resolve,tls=lambda *_:self.fail('No connection allowed'),cancelled=lambda:stopped)


class CompareTests(unittest.TestCase):
    def test_same_observations(self):self.assertEqual(compare(snap(obs()),snap(obs())).changes[0].codes,('same_observations',))
    def test_migration_with_cert_change(self):
        a=obs();b=obs(host='example.org',addresses=(PUBLIC2,),fp='b'*64,http=503,expiry='2030-01-01T00:00:00+00:00')
        codes=compare(snap(a),snap(b)).changes[0].codes
        for key in ('endpoint_target_changed','resolved_addresses_changed','sampled_address_changed','verified_certificate_changed','http_status_changed','certificate_expiry_changed'):self.assertIn(key,codes)
    def test_ssh_changed_key_alert(self):
        a=obs(kind='ssh',state='ssh_keys_observed_unverified',keys=(observed_key(1),));b=obs(kind='ssh',host='example.org',state='ssh_keys_observed_unverified',keys=(observed_key(2),))
        report=compare(snap(a),snap(b));self.assertIn('ssh_observed_keys_changed_verify_out_of_band',report.changes[0].codes);self.assertIn('verify',comparison_text(report,'en'))
    def test_ssh_no_keys_not_identity_change(self):
        a=obs(kind='ssh',state='ssh_keys_observed_unverified',keys=(observed_key(1),));b=obs(kind='ssh',state='ssh_keys_not_observed')
        codes=compare(snap(a),snap(b)).changes[0].codes;self.assertIn('ssh_key_visibility_changed',codes);self.assertNotIn('ssh_observed_keys_changed_verify_out_of_band',codes)
    def test_both_fail_not_success(self):
        a=obs(state='timeout',fp=None,http=None,expiry=None);self.assertEqual(compare(snap(a),snap(a)).changes[0].codes,('no_new_evidence',))
    def test_redact(self):
        a=snap(obs(alias='private_alias',host='private.example',kind='ssh',state='ssh_keys_observed_unverified',keys=(observed_key(1),)))
        for report in (json.dumps(a.redacted()),snapshot_text(a,'en'),compare(a,a).to_json(),comparison_text(compare(a,a),'ru')):
            self.assertNotIn('private_alias',report);self.assertNotIn('private.example',report);self.assertNotIn(PUBLIC,report);self.assertNotIn(observed_key(1),report)
    def test_file_roundtrip_and_overwrite_refused(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'snapshot.json';value=snap(obs());save_snapshot(path,value);self.assertEqual(load_snapshot(path),value)
            with self.assertRaises(FileExistsError):save_snapshot(path,value)
    def test_malformed_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'snapshot.json';path.write_text('{"schema":1,"observations":[]}',encoding='utf-8')
            with self.assertRaises(ValueError):load_snapshot(path)
            data=json.loads(snap(obs()).to_json());data['observations'][0]['addresses']=['127.0.0.1'];path.write_text(json.dumps(data))
            with self.assertRaises(ValueError):load_snapshot(path)
    def test_inconsistent_snapshot_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'snapshot.json'
            for changes in ({'cert_sha256':None},{'http_status':None},{'probe_state':'http_unknown'}, {'tested_address':None}):
                payload=json.loads(snap(obs()).to_json());payload['observations'][0].update(changes)
                path.write_text(json.dumps(payload),encoding='utf-8')
                with self.assertRaises(ValueError):load_snapshot(path)
    def test_cli_compare_local(self):
        with tempfile.TemporaryDirectory() as d:
            a=Path(d)/'a.json';b=Path(d)/'b.json';save_snapshot(a,snap(obs()));save_snapshot(b,snap(obs(http=503)))
            r=subprocess.run([sys.executable,'-m','serverpassport','compare',str(a),str(b),'--json'],capture_output=True,text=True,timeout=5)
            self.assertEqual(r.returncode,0);self.assertIn('http_status_changed',json.loads(r.stdout)['changes'][0]['codes']);self.assertNotIn(HOST,r.stdout)
    def test_cli_private_destination_blocked_without_network(self):
        r=subprocess.run([sys.executable,'-m','serverpassport','capture','--ssh','node=127.0.0.1'],capture_output=True,text=True,timeout=5)
        self.assertEqual(r.returncode,2)

if __name__=='__main__':unittest.main()
