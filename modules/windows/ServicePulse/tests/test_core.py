import json,subprocess,sys,threading,unittest
from unittest.mock import patch
from servicepulse.core import (Cancelled,History,ServiceState,Snapshot,WINDOWS_SCRIPT,capture,linux_query,monitor,normalize_names,parse_systemd,parse_windows,transitions,validate_monitor,windows_query)
from servicepulse.gui import parse_lines
from servicepulse.labels import snapshot_text,state_text

STAMP='2026-01-02T03:04:05+00:00'


def snap(*states,backend='systemd'):return Snapshot(STAMP,backend,states)


class Validation(unittest.TestCase):
    def test_windows_exact(self):self.assertEqual(normalize_names(['Spooler','Foo Service','Talven$Agent'],'Windows'),('Spooler','Foo Service','Talven$Agent'))
    def test_linux_suffix_instance(self):self.assertEqual(normalize_names(['nginx','foo@bar.service'],'Linux'),('nginx.service','foo@bar.service'))
    def test_windows_reject_metacharacters(self):
        for name in ['*','a*','a?','a[x]','name;Stop-Service','\'x\'','a`b','-Name','a\nb','x\\host','a/b']:
            with self.subTest(name=name),self.assertRaises(ValueError):normalize_names([name],'Windows')
    def test_linux_reject_commands_globs_and_remote(self):
        for name in ['--host=x','ssh.service; reboot','*','x?.service','x.socket','x.timer','x@.service','/etc/passwd','x\ny','foo bar']:
            with self.subTest(name=name),self.assertRaises(ValueError):normalize_names([name],'Linux')
    def test_duplicates(self):
        with self.assertRaises(ValueError):normalize_names(['Spooler','spooler'],'Windows')
        with self.assertRaises(ValueError):normalize_names(['nginx','nginx.service'],'Linux')
    def test_count_bound(self):
        with self.assertRaises(ValueError):normalize_names([],'Linux')
        with self.assertRaises(ValueError):normalize_names([f'x{i}' for i in range(17)],'Linux')
    def test_monitor_limits(self):
        for interval,count in [(4,1),(3601,1),(float('nan'),1),(5,0),(5,241),(5,1.2)]:
            with self.assertRaises(ValueError):validate_monitor(interval,count)
        validate_monitor(5,1);validate_monitor(3600,240)
    def test_parse_gui_lines(self):self.assertEqual(parse_lines('# comment\nnginx\n\nssh.service','Linux'),('nginx.service','ssh.service'))


class WindowsFixtures(unittest.TestCase):
    def test_parse_statuses(self):
        payload=json.dumps([{'name':'Foo','status':'Running'},{'name':'bar','status':'Stopped'},{'name':'x','status':'missing'},{'name':'y','status':'permission_denied'},{'name':'z','status':'StartPending'}])
        result=parse_windows(payload,('foo','bar','x','y','z','unknown'));self.assertEqual([x.status for x in result],['running','stopped','missing','permission_denied','starting','unknown'])
    def test_invalid_json_and_duplicates(self):
        self.assertEqual(parse_windows('not json',('a',))[0].status,'unknown')
        self.assertEqual(parse_windows('{"name":"a","status":"Running"}',('a',))[0].status,'unknown')
        self.assertEqual(parse_windows('[{"name":"a","status":"Running"},{"name":"A","status":"Stopped"}]',('a',))[0].status,'unknown')
    def test_ignore_unselected_rows_and_sensitive_fields(self):
        result=parse_windows('[{"name":"requested","status":"Running","path":"secret path"},{"name":"other","status":"Running"}]',('requested',))
        self.assertEqual(len(result),1);self.assertEqual(result[0].detail,'scm_status')
    def test_query_names_in_data_not_script(self):
        seen=[]
        def runner(args,timeout,env):
            seen.append((args,timeout,env));return subprocess.CompletedProcess(args,0,'[{"name":"Foo Service","status":"Running"}]','')
        result=windows_query(('Foo Service',),runner=runner)
        args,timeout,env=seen[0];self.assertEqual(timeout,10);self.assertNotIn('Foo Service',args);self.assertEqual(json.loads(env['SERVICEPULSE_NAMES']),['Foo Service']);self.assertIn('Get-Service',args[-1]);self.assertNotIn('Restart-Service',args[-1]);self.assertNotIn('Get-WinEvent',args[-1]);self.assertEqual(result[0].status,'running')
    def test_fixed_system_path_and_no_fallback(self):
        seen=[]
        def runner(args,timeout,env):
            seen.append(args[0]);return subprocess.CompletedProcess(args,0,'[{"name":"a","status":"Running"}]','')
        with patch('servicepulse.core.windows_system_directory',return_value=r'D:\Windows\System32'):
            self.assertEqual(windows_query(('a',),runner=runner)[0].status,'running')
        self.assertEqual(seen,[r'D:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe'])
        with patch('servicepulse.core.windows_system_directory',return_value=None):
            self.assertEqual(windows_query(('a',),runner=lambda *_:self.fail('No fallback command'))[0].status,'unavailable')
    def test_backend_timeout_and_permission(self):
        self.assertEqual(windows_query(('a',),runner=lambda *_:None)[0].status,'unavailable')
        self.assertEqual(windows_query(('a',),runner=lambda *_:subprocess.CompletedProcess([],1,'','Access denied: secret'))[0].status,'permission_denied')
    def test_cancel_before_query(self):
        with self.assertRaises(Cancelled):windows_query(('a',),lambda:True,runner=lambda *_:self.fail('No execution'))


class LinuxFixtures(unittest.TestCase):
    def test_active_exited_not_running_claim(self):
        result=parse_systemd('foo.service','LoadState=loaded\nActiveState=active\nSubState=exited\n','',0)
        self.assertEqual(result,ServiceState('foo.service','active','loaded/exited'))
    def test_failed(self):self.assertEqual(parse_systemd('foo','LoadState=loaded\nActiveState=failed\nSubState=failed','',0).status,'failed')
    def test_missing(self):
        self.assertEqual(parse_systemd('foo','LoadState=not-found\nActiveState=inactive','',0).status,'missing')
        self.assertEqual(parse_systemd('foo','','Unit foo.service could not be found.',1).status,'missing')
    def test_permission_distinct_from_missing(self):self.assertEqual(parse_systemd('foo','','Failed to connect to bus: Permission denied',1).status,'permission_denied')
    def test_backend_unavailable_not_missing(self):self.assertEqual(parse_systemd('foo','','System has not been booted with systemd as init system',1).status,'unavailable')
    def test_bad_values_and_secret_omission(self):
        result=parse_systemd('foo','LoadState=secret value\nActiveState=bogus\nSubState=private path\nExecStart=/secret/path','',0)
        self.assertEqual(result.status,'unknown');self.assertEqual(result.detail,'unknown/unknown');self.assertNotIn('secret',result.detail)
    def test_exact_systemctl_call(self):
        seen=[]
        def runner(args,timeout):seen.append((args,timeout));return subprocess.CompletedProcess(args,0,'LoadState=loaded\nActiveState=active\nSubState=running','')
        result=linux_query(('nginx.service','ssh.service'),runner=runner);self.assertEqual(len(seen),2)
        self.assertEqual(seen[0],(['systemctl','--no-pager','show','--property=LoadState','--property=ActiveState','--property=SubState','--','nginx.service'],3));self.assertEqual(result[1].name,'ssh.service')
    def test_timeout_unavailable(self):self.assertEqual(linux_query(('a.service',),runner=lambda *_:None)[0].status,'unavailable')
    def test_cancel_between_services(self):
        calls=[]
        def runner(*_):calls.append(1);return None
        with self.assertRaises(Cancelled):linux_query(('a.service','b.service'),lambda:bool(calls),runner=runner)
        self.assertEqual(len(calls),1)


class Monitor(unittest.TestCase):
    def test_capture_normalizes(self):
        result=capture(['nginx'],system='Linux',linux=lambda names,_:tuple(ServiceState(n,'active','loaded/running') for n in names))
        self.assertEqual(result.services[0].name,'nginx.service');self.assertEqual(result.backend,'systemd')
    def test_changes_states_and_detail(self):
        a=snap(ServiceState('a','active','loaded/running'),ServiceState('b','active','loaded/running'))
        b=snap(ServiceState('a','inactive','loaded/dead'),ServiceState('b','active','loaded/exited'))
        result=transitions(a,b);self.assertEqual(len(result),2);self.assertEqual(result[0].before,'active');self.assertEqual(result[0].after,'inactive');self.assertEqual(result[1].detail,'loaded/exited')
    def test_no_false_transition_new_name_or_backend(self):
        a=snap(ServiceState('a','active'));b=snap(ServiceState('b','active'));self.assertEqual(transitions(a,b),())
        self.assertEqual(transitions(a,snap(ServiceState('a','inactive'),backend='windows-scm')),())
    def test_history_bounded_redacted(self):
        history=History(2)
        for state in ('active','inactive','failed'):history.add(snap(ServiceState('private-name',state,'loaded/running')))
        data=json.loads(history.to_json());self.assertEqual(len(data['snapshots']),2);self.assertEqual(data['snapshots'][0]['services'][0]['service'],'service-1');self.assertNotIn('private-name',history.to_json());self.assertIn('private-name',history.to_json(True))
    def test_monitor_sequential_finite(self):
        waits=[];snapshots=[];calls=[]
        class Stop:
            def is_set(self):return False
            def wait(self,n):waits.append(n);return False
        def provider(names,**kw):calls.append(names);return snap(ServiceState(names[0],'active'))
        history=monitor(['nginx'],5,3,Stop(),snapshots.append,provider=provider,system='Linux')
        self.assertEqual(len(history.snapshots),3);self.assertEqual(len(calls),3);self.assertEqual(waits,[5,5]);self.assertEqual(len(snapshots),3)
    def test_stop_before_and_during(self):
        stop=threading.Event();stop.set();history=monitor(['nginx'],5,3,stop,provider=lambda *_,**__:self.fail('no query'),system='Linux');self.assertFalse(history.snapshots)
        stop.clear()
        def provider(*_,**__):stop.set();return snap(ServiceState('nginx.service','active'))
        self.assertFalse(monitor(['nginx'],5,3,stop,provider=provider,system='Linux').snapshots)
    def test_monitor_cancelled_query(self):
        def provider(*_,**__):raise Cancelled()
        self.assertFalse(monitor(['nginx'],5,1,provider=provider,system='Linux').snapshots)
    def test_status_translation(self):
        self.assertEqual(state_text('permission_denied','ru'),'Доступ запрещён');self.assertIn('не подтверждает',snapshot_text(snap(ServiceState('a','active')),'ru'))


class Cli(unittest.TestCase):
    def test_actual_local_snapshot(self):
        import platform
        name='Spooler' if platform.system()=='Windows' else 'servicepulse-nonexistent-test.service'
        if platform.system() not in ('Windows','Linux'):self.skipTest('unsupported platform')
        r=subprocess.run([sys.executable,'-m','servicepulse',name,'--json'],capture_output=True,text=True,timeout=20);self.assertIn(r.returncode,(0,1));payload=json.loads(r.stdout)
        self.assertEqual(payload['snapshots'][0]['services'][0]['service'],'service-1');self.assertNotIn(name,r.stdout)
    def test_cli_invalid(self):
        r=subprocess.run([sys.executable,'-m','servicepulse','*','--json'],capture_output=True,text=True,timeout=5);self.assertEqual(r.returncode,2)
    def test_cli_version(self):
        r=subprocess.run([sys.executable,'-m','servicepulse','--version'],capture_output=True,text=True,timeout=5);self.assertEqual(r.stdout.strip(),'0.1.0')

if __name__=='__main__':unittest.main()
