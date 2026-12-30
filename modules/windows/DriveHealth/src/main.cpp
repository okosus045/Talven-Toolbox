#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <ctime>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <map>
#include <optional>
#include <regex>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>
#ifdef _WIN32
#include <windows.h>
#include <commdlg.h>
#else
#include <sys/stat.h>
#include <sys/wait.h>
#include <fcntl.h>
#include <unistd.h>
#include <csignal>
#include <cerrno>
#endif
using namespace std;
namespace fs=std::filesystem;
using Time=chrono::steady_clock;
constexpr size_t MAX_OUTPUT=2*1024*1024;
// Bounded JSON syntax parser; only allowlisted fields are ever exported.
struct J{enum Kind{Null,Bool,Number,String,Obj,Array}kind=Null;string text;map<string,J>object;vector<J>array;const J&get(const string&k)const{static J n;auto i=object.find(k);return i==object.end()?n:i->second;}};
struct Parser{const string&s;size_t p=0,nodes=0;void ws(){while(p<s.size()&&(s[p]==' '||s[p]=='\t'||s[p]=='\r'||s[p]=='\n'))p++;}char peek(){ws();return p<s.size()?s[p]:'\0';}void expect(char c){if(peek()!=c)throw runtime_error("Malformed JSON");p++;}string str(){expect('"');string out;while(p<s.size()){unsigned char c=s[p++];if(c=='"')return out;if(c<32)throw runtime_error("Invalid string");if(c=='\\'){if(p>=s.size())throw runtime_error("Invalid escape");c=s[p++];if(c=='u'){for(int i=0;i<4;i++){if(p>=s.size()||!isxdigit((unsigned char)s[p++]))throw runtime_error("Invalid Unicode escape");}out+='?';continue;}if(string("\"\\/bfnrt").find(char(c))==string::npos)throw runtime_error("Invalid escape");if(c!='\''&&string("bfnrt").find(char(c))!=string::npos)out+='?';else out+=char(c);}else out+=char(c);}throw runtime_error("Unterminated string");}
 J value(int depth=0){if(depth>32||++nodes>150000)throw runtime_error("JSON structure limit");char c=peek();J j;if(c=='{'){j.kind=J::Obj;p++;if(peek()=='}'){p++;return j;}while(true){string k=str();expect(':');if(j.object.count(k))throw runtime_error("Duplicate JSON key");j.object.emplace(k,value(depth+1));if(peek()=='}'){p++;return j;}expect(',');}}if(c=='['){j.kind=J::Array;p++;if(peek()==']'){p++;return j;}while(true){j.array.push_back(value(depth+1));if(peek()==']'){p++;return j;}expect(',');}}
 if(c=='"'){j.kind=J::String;j.text=str();return j;}for(auto x:{string("null"),string("true"),string("false")})if(s.compare(p,x.size(),x)==0){p+=x.size();j.kind=x=="null"?J::Null:J::Bool;j.text=x;return j;}
 size_t start=p;while(p<s.size()&&string("-+0123456789.eE").find(s[p])!=string::npos)p++;if(p==start||p-start>32)throw runtime_error("Invalid JSON scalar");j.kind=J::Number;j.text=s.substr(start,p-start);static const regex number("-?(0|[1-9][0-9]*)(\\.[0-9]+)?([eE][+-]?[0-9]+)?");if(!regex_match(j.text,number))throw runtime_error("Invalid JSON number");return j;}
 J parse(){auto j=value();ws();if(p!=s.size())throw runtime_error("Trailing JSON");return j;}};
J parse_json(string raw){if(raw.size()>MAX_OUTPUT)throw runtime_error("Output limit");if(raw.rfind("\xef\xbb\xbf",0)==0)raw.erase(0,3);Parser p{raw};return p.parse();}
string lower(string s){for(char&c:s)if(c>='A'&&c<='Z')c=char(c+32);return s;}
string quote(const string&s){ostringstream out;out<<"\"";for(unsigned char c:s){if(c=='"'||c=='\\')out<<'\\'<<char(c);else if(c<32)out<<"\\u"<<hex<<setw(4)<<setfill('0')<<int(c)<<dec;else out<<char(c);}out<<"\"";return out.str();}
optional<string> uint_num(const J&j,uint64_t maxv=UINT64_MAX){if(j.kind!=J::Number&&j.kind!=J::String)return {};if(j.text.empty()||j.text.size()>20||!all_of(j.text.begin(),j.text.end(),[](char c){return c>='0'&&c<='9';}))return {};try{auto n=stoull(j.text);if(n>maxv)return {};return to_string(n);}catch(...){return {};}}
optional<double> real_num(const J&j,double lo,double hi){if(j.kind!=J::Number&&j.kind!=J::String)return {};try{size_t n;auto v=stod(j.text,&n);if(n!=j.text.size()||!isfinite(v)||v<lo||v>hi)return {};return v;}catch(...){return {};}}
string enumval(const J&j,const vector<string>&values){if(j.kind!=J::String)return "Unknown";for(auto&s:values)if(lower(j.text)==lower(s))return s;return "Unknown";}
const vector<string> BUS={"SATA","ATA","SAS","SCSI","NVMe","USB","RAID","Virtual","File-backed virtual","Storage Spaces","iSCSI","VirtIO","MMC","SD","Fibre Channel","ATAPI"},OPS={"OK","Degraded","Predictive Failure","Error","Stressed","Non-Recoverable Error","Starting","Stopping","Stopped","In Service","No Contact","Lost Communication","Supporting Entity in Error","Completed","Power Mode","Unknown","Running","Online","Offline"};
struct Disk{string name,media="Unknown",bus="Unknown",health="Unknown",health_source,temp_source,reliability="unavailable";vector<string>ops;optional<string>size,hours,read_errors,write_errors,media_errors,critical;optional<double>temp,wear;};
struct Report{string platform,captured;vector<Disk>disks;vector<string>errors,notes;bool truncated=false,smart=false;};
string utc(){time_t t=time(nullptr);tm out{};
#ifdef _WIN32
 gmtime_s(&out,&t);
#else
 gmtime_r(&t,&out);
#endif
 char b[40];strftime(b,sizeof b,"%Y-%m-%dT%H:%M:%SZ",&out);return b;}
string opt(const optional<string>&x){return x?*x:"null";}string opt(const optional<double>&x){if(!x)return "null";ostringstream s;s<<setprecision(12)<<*x;return s.str();}
string strnull(const string&s){return s.empty()?"null":quote(s);}
string string_array(const vector<string>&x){string out="[";bool first=true;for(auto&s:x){if(!first)out+=",";first=false;out+=quote(s);}return out+"]";}
string json_report(const Report&r){ostringstream s;s<<"{\"schema\":1,\"kind\":\"drive_health_evidence\",\"captured_utc\":"<<quote(r.captured.empty()?utc():r.captured)<<",\"platform\":"<<quote(r.platform)<<",\"truncated\":"<<(r.truncated?"true":"false")<<",\"smart_requested\":"<<(r.smart?"true":"false")<<",\"errors\":"<<string_array(r.errors)<<",\"notes\":"<<string_array(r.notes)<<",\"disks\":[";bool first=true;size_t i=0;for(auto&d:r.disks){if(!first)s<<",";first=false;s<<"{\"disk\":\"Disk "<<++i<<"\",\"size_bytes\":"<<opt(d.size)<<",\"media_type\":"<<quote(d.media)<<",\"bus_type\":"<<quote(d.bus)<<",\"health\":"<<quote(d.health)<<",\"health_source\":"<<strnull(d.health_source)<<",\"operational\":"<<string_array(d.ops)<<",\"temperature_c\":"<<opt(d.temp)<<",\"temperature_source\":"<<strnull(d.temp_source)<<",\"wear_percent_used\":"<<opt(d.wear)<<",\"power_on_hours\":"<<opt(d.hours)<<",\"read_errors_uncorrected\":"<<opt(d.read_errors)<<",\"write_errors_uncorrected\":"<<opt(d.write_errors)<<",\"nvme_media_errors\":"<<opt(d.media_errors)<<",\"nvme_critical_warning\":"<<opt(d.critical)<<",\"reliability_status\":"<<quote(d.reliability)<<"}";}s<<"]}\n";return s.str();}
string plain(const Report&r){ostringstream s;s<<r.platform<<" | "<<r.disks.size()<<" observed disks"<<(r.truncated?" (truncated)":"")<<"\n";size_t i=0;for(auto&d:r.disks){s<<"Disk "<<++i<<" | "<<(d.size?*d.size+" B":"unknown size")<<" | "<<d.media<<" | "<<d.bus<<"\n  Health: "<<d.health<<" | temperature "<<(d.temp?opt(d.temp)+" C":"unknown")<<" | wear "<<(d.wear?opt(d.wear)+"%":"unknown")<<" | "<<d.reliability<<"\n";}for(auto&e:r.errors)s<<"UNAVAILABLE: "<<e<<"\n";s<<"Reported evidence only; not a remaining-life prediction.\n";return s.str();}
void windows_parse(const J&j,Report&r){auto&a=j.get("disks");if(a.kind!=J::Array)throw runtime_error("Invalid storage output");r.truncated=a.array.size()>32||j.get("truncated").text=="true";for(auto&x:a.array){if(r.disks.size()>=32)break;if(x.kind!=J::Obj)continue;Disk d;d.size=uint_num(x.get("size_bytes"));d.media=enumval(x.get("media_type"),{"SSD","HDD","SCM"});d.bus=enumval(x.get("bus_type"),BUS);d.health=enumval(x.get("health"),{"Healthy","Warning","Unhealthy","Unknown"});if(d.health!="Unknown")d.health_source="Windows PhysicalDisk";auto&ops=x.get("operational");if(ops.kind==J::Array)for(auto&o:ops.array){if(d.ops.size()>=10)break;d.ops.push_back(enumval(o,OPS));}
 if(x.get("reliability_status").text=="reported"){d.reliability="reported";d.temp=real_num(x.get("temperature_c"),-40,125);if(d.temp)d.temp_source="Windows StorageReliabilityCounter";d.wear=real_num(x.get("wear_percent_used"),0,100);d.hours=uint_num(x.get("power_on_hours"));d.read_errors=uint_num(x.get("read_errors_uncorrected"));d.write_errors=uint_num(x.get("write_errors_uncorrected"));}r.disks.push_back(std::move(d));}}
void smart_parse(const J&j,int exit,Disk&d){if(j.kind!=J::Obj)throw runtime_error("Invalid SMART output");auto passed=j.get("smart_status").get("passed");bool known=false;if(passed.kind==J::Bool){d.health=passed.text=="true"?"SMART passed (reported)":"SMART failed (reported)";d.health_source="smartctl report";known=true;}
 auto&nv=j.get("nvme_smart_health_information_log");auto t=real_num(j.get("temperature").get("current"),-40,125);if(!t)t=real_num(nv.get("temperature"),-40,125);if(t){d.temp=t;d.temp_source="smartctl report";known=true;}d.hours=uint_num(j.get("power_on_time").get("hours"));if(!d.hours)d.hours=uint_num(nv.get("power_on_hours"));d.wear=real_num(nv.get("percentage_used"),0,255);d.media_errors=uint_num(nv.get("media_errors"));d.critical=uint_num(nv.get("critical_warning"),255);known=known||d.hours||d.wear||d.media_errors||d.critical;d.reliability=known?(exit<0||(exit&7)?"reported partial":"reported"):"unavailable";}
struct Query{string output;int code;};
#ifdef _WIN32
wstring wide(const string&s){int n=MultiByteToWideChar(CP_UTF8,0,s.data(),int(s.size()),nullptr,0);if(n<=0)return {};wstring out(n,L'\0');MultiByteToWideChar(CP_UTF8,0,s.data(),int(s.size()),out.data(),n);return out;}
string b64_utf16(const string&s){static const string alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";vector<unsigned char>b;for(unsigned char c:s){b.push_back(c);b.push_back(0);}string out;for(size_t i=0;i<b.size();i+=3){unsigned x=unsigned(b[i])<<16;if(i+1<b.size())x|=unsigned(b[i+1])<<8;if(i+2<b.size())x|=b[i+2];out+=alphabet[(x>>18)&63];out+=alphabet[(x>>12)&63];out+=i+1<b.size()?alphabet[(x>>6)&63]:'=';out+=i+2<b.size()?alphabet[x&63]:'=';}return out;}
const string SCRIPT=R"PS($ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
$env:PSModulePath=$PSHOME+'\Modules'
Import-Module ($PSHOME+'\Modules\Storage\Storage.psd1') -ErrorAction Stop
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$disks=@(Storage\Get-PhysicalDisk -ErrorAction Stop)
$items=@()
foreach ($d in ($disks | Select-Object -First 32)) {
 $counter=$null
 $state='unavailable'
 try {$counter=Storage\Get-StorageReliabilityCounter -PhysicalDisk $d -ErrorAction Stop | Select-Object -First 1; if ($null -ne $counter) {$state='reported'}} catch {$state='unavailable'}
 $items += [pscustomobject]@{
 size_bytes=$d.Size;media_type=[string]$d.MediaType;bus_type=[string]$d.BusType;health=[string]$d.HealthStatus
 operational=@($d.OperationalStatus | ForEach-Object {[string]$_});reliability_status=$state;temperature_c=$counter.Temperature
 wear_percent_used=$counter.Wear;power_on_hours=$counter.PowerOnHours;read_errors_uncorrected=$counter.ReadErrorsUncorrected;write_errors_uncorrected=$counter.WriteErrorsUncorrected
 }
}
[pscustomobject]@{disks=@($items);truncated=($disks.Count -gt 32)} | Microsoft.PowerShell.Utility\ConvertTo-Json -Compress -Depth 4
)PS";
optional<Query> windows_query(atomic<bool>&stop){wchar_t sys[32768];UINT n=GetSystemDirectoryW(sys,32768);if(!n||n>=32768)return {};fs::path exe=fs::path(sys)/L"WindowsPowerShell"/L"v1.0"/L"powershell.exe";wstring command=L"\""+exe.wstring()+L"\" -NoLogo -NoProfile -NonInteractive -EncodedCommand "+wide(b64_utf16(SCRIPT));
 SECURITY_ATTRIBUTES sa{sizeof(sa),nullptr,TRUE};HANDLE rd=nullptr,wr=nullptr;if(!CreatePipe(&rd,&wr,&sa,0))return {};if(!SetHandleInformation(rd,HANDLE_FLAG_INHERIT,0)){CloseHandle(rd);CloseHandle(wr);return {};}
 HANDLE nul=CreateFileW(L"NUL",GENERIC_READ|GENERIC_WRITE,FILE_SHARE_READ|FILE_SHARE_WRITE,&sa,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr);if(nul==INVALID_HANDLE_VALUE){CloseHandle(rd);CloseHandle(wr);return {};}
 STARTUPINFOW si{};si.cb=sizeof(si);si.dwFlags=STARTF_USESTDHANDLES;si.hStdInput=nul;si.hStdError=nul;si.hStdOutput=wr;PROCESS_INFORMATION pi{};
 BOOL ok=CreateProcessW(exe.c_str(),command.data(),nullptr,nullptr,TRUE,CREATE_NO_WINDOW,nullptr,nullptr,&si,&pi);CloseHandle(wr);CloseHandle(nul);if(!ok){CloseHandle(rd);return {};}CloseHandle(pi.hThread);
 string raw;auto end=Time::now()+chrono::seconds(35);bool complete=false,failed=false;
 while(!stop&&Time::now()<end){DWORD avail=0;if(!PeekNamedPipe(rd,nullptr,0,nullptr,&avail,nullptr)){if(GetLastError()==ERROR_BROKEN_PIPE){if(WaitForSingleObject(pi.hProcess,100)==WAIT_OBJECT_0)complete=true;}else failed=true;break;}
 if(avail){char buf[4096];DWORD read=0;if(!ReadFile(rd,buf,min<DWORD>(avail,sizeof buf),&read,nullptr)){failed=true;break;}raw.append(buf,read);if(raw.size()>MAX_OUTPUT){failed=true;break;}}
 else if(WaitForSingleObject(pi.hProcess,0)==WAIT_OBJECT_0){complete=true;break;}else this_thread::sleep_for(chrono::milliseconds(30));}
 DWORD code=0;if(!complete){TerminateProcess(pi.hProcess,1);WaitForSingleObject(pi.hProcess,2000);}else GetExitCodeProcess(pi.hProcess,&code);CloseHandle(pi.hProcess);CloseHandle(rd);if(!complete||failed||stop)return {};return Query{raw,int(code)};
}
#else
string fixed_exe(const vector<string>&paths){for(auto&p:paths)if(access(p.c_str(),X_OK)==0)return p;return {};}
optional<Query> query(vector<string> args,atomic<bool>&stop,double seconds){if(args.empty()||stop)return {};int fd[2];if(pipe(fd))return {};vector<char*>av;for(auto&s:args)av.push_back(s.data());av.push_back(nullptr);pid_t child=fork();if(child<0){close(fd[0]);close(fd[1]);return {};}
 if(child==0){close(fd[0]);dup2(fd[1],STDOUT_FILENO);close(fd[1]);int nul=open("/dev/null",O_RDWR);if(nul>=0){dup2(nul,STDIN_FILENO);dup2(nul,STDERR_FILENO);close(nul);}const char* env[]={"LC_ALL=C","PATH=/usr/bin:/bin",nullptr};execve(args[0].c_str(),av.data(),const_cast<char*const*>(env));_exit(127);}
 close(fd[1]);fcntl(fd[0],F_SETFL,fcntl(fd[0],F_GETFL)|O_NONBLOCK);string out;auto end=Time::now()+chrono::duration<double>(seconds);int status=0;bool finished=false,invalid=false,eof=false;
 while(!stop&&Time::now()<end){char b[4096];ssize_t n=read(fd[0],b,sizeof b);if(n>0){out.append(b,size_t(n));if(out.size()>MAX_OUTPUT){invalid=true;break;}}else if(n==0)eof=true;else if(errno!=EAGAIN&&errno!=EWOULDBLOCK&&errno!=EINTR){invalid=true;break;}if(!finished){auto result=waitpid(child,&status,WNOHANG);if(result==child)finished=true;else if(result<0&&errno!=EINTR){invalid=true;if(errno==ECHILD)finished=true;break;}}if(finished&&eof)break;this_thread::sleep_for(chrono::milliseconds(15));}
 close(fd[0]);if(!finished){kill(child,SIGKILL);while(waitpid(child,&status,0)<0&&errno==EINTR){}return {};}if(stop||invalid||!eof||!WIFEXITED(status))return {};return Query{out,WEXITSTATUS(status)};
}
string readsmall(const fs::path&p){ifstream f(p,ios::binary);if(!f)return {};char b[256];f.read(b,sizeof b);auto n=f.gcount();if(!n||n==sizeof b)return {};string s(b,size_t(n));auto a=s.find_first_not_of(" \r\n\t"),z=s.find_last_not_of(" \r\n\t");return a==string::npos?"":s.substr(a,z-a+1);}
bool kernel_name(const string&s){static const regex rx("[A-Za-z0-9._-]{1,64}");return s!="."&&s!=".."&&regex_match(s,rx);}
J scalar(string s){J j;j.kind=J::String;j.text=std::move(s);return j;}
optional<double> temp_sys(const fs::path&root,const string&name){if(!kernel_name(name))return {};for(auto q:{root/name/"device/hwmon",root/name/"hwmon"}){error_code ec;int count=0;for(fs::directory_iterator i(q,ec),e;!ec&&i!=e&&count<8;i.increment(ec)){if(i->path().filename().string().rfind("hwmon",0)!=0)continue;count++;string driver=readsmall(i->path()/"name");if(driver!="drivetemp"&&driver!="nvme")continue;auto v=real_num(scalar(readsmall(i->path()/"temp1_input")),-40000,125000);if(v)return *v/1000;}}return {};}
void decorate(Disk&d,const fs::path&root){string s=readsmall(root/d.name/"device/state");if(!s.empty())d.ops.push_back(enumval(scalar(s),OPS));d.temp=temp_sys(root,d.name);if(d.temp)d.temp_source="Linux disk hwmon";}
void lsblk_parse(const J&j,Report&r,const fs::path&root){auto&a=j.get("blockdevices");if(a.kind!=J::Array)throw runtime_error("Invalid lsblk output");for(auto&x:a.array){if(x.get("type").text!="disk"||!kernel_name(x.get("name").text))continue;if(r.disks.size()>=32){r.truncated=true;continue;}Disk d;d.name=x.get("name").text;d.size=uint_num(x.get("size"));auto rota=x.get("rota").text;if(rota=="true"||rota=="1")d.media="HDD (rotational flag)";else if(rota=="false"||rota=="0")d.media="Non-rotational (reported flag)";d.bus=enumval(x.get("tran"),BUS);decorate(d,root);r.disks.push_back(std::move(d));}}
void sysfs_inventory(Report&r,const fs::path&root){static const regex disk("(sd[a-z]+|hd[a-z]+|vd[a-z]+|xvd[a-z]+|nvme[0-9]+n[0-9]+|mmcblk[0-9]+)");error_code ec;for(fs::directory_iterator i(root,ec),e;!ec&&i!=e;i.increment(ec)){string n=i->path().filename().string();if(!regex_match(n,disk))continue;error_code p;if(fs::exists(i->path()/"partition",p))continue;if(r.disks.size()>=32){r.truncated=true;continue;}Disk d;d.name=n;auto size=uint_num(scalar(readsmall(i->path()/"size")),UINT64_MAX/512);if(size)d.size=to_string(stoull(*size)*512);string rota=readsmall(i->path()/"queue/rotational");if(rota=="1")d.media="HDD (rotational flag)";else if(rota=="0")d.media="Non-rotational (reported flag)";decorate(d,root);r.disks.push_back(std::move(d));}if(ec)r.errors.push_back("Sysfs inventory unavailable or partial");}
#endif
Report inventory(bool smart,atomic<bool>&stop){Report r;r.captured=utc();r.smart=smart;r.notes={"OS/controller reported evidence only; no predictive guarantee.","Disk labels report-local. No serials, mount/device paths, models or friendly names exported.","Rotational flag does not prove SSD technology; inventory may include virtual disks.","Wear and NVMe percentage used are estimates, not remaining lifespan.","No self-tests, stress tests, raw writes, repair, elevation or background monitoring."};
#ifdef _WIN32
 r.platform="Windows";if(smart)r.errors.push_back("Optional smartctl query is Linux-only");auto q=windows_query(stop);if(!q||q->code!=0)r.errors.push_back("Storage query unavailable or failed");else try{windows_parse(parse_json(q->output),r);}catch(...){r.errors.push_back("Storage output invalid");}
#else
 r.platform="Linux";const fs::path root="/sys/class/block";string exe=fixed_exe({"/usr/bin/lsblk","/bin/lsblk"});bool fallback=true;if(!exe.empty()){auto q=query({exe,"-J","-b","-d","-o","NAME,TYPE,SIZE,ROTA,TRAN"},stop,12);if(q&&q->code==0)try{lsblk_parse(parse_json(q->output),r,root);fallback=false;}catch(...){}}
 if(stop)throw runtime_error("Cancelled");
 if(fallback){r.disks.clear();r.truncated=false;r.errors.push_back("lsblk unavailable/invalid; bounded sysfs fallback");sysfs_inventory(r,root);}
 if(smart){string sc=fixed_exe({"/usr/sbin/smartctl","/usr/bin/smartctl","/sbin/smartctl"});if(sc.empty())r.errors.push_back("smartctl unavailable; no installation attempted");else{r.notes.push_back("Opt-in smartctl standby guard may still wake devices if unsupported.");auto end=Time::now()+chrono::seconds(60);for(auto&d:r.disks){if(stop)throw runtime_error("Cancelled");if(Time::now()>=end){d.reliability="not queried (budget limit)";continue;}fs::path device=fs::path("/dev")/d.name;struct stat s{};if(!kernel_name(d.name)||lstat(device.c_str(),&s)||!S_ISBLK(s.st_mode)){d.reliability="device node unavailable";continue;}auto q=query({sc,"-n","standby","-H","-A","-j",device.string()},stop,min(5.,max(.2,chrono::duration<double>(end-Time::now()).count())));if(!q){d.reliability="SMART unavailable";continue;}try{smart_parse(parse_json(q->output),q->code,d);}catch(...){d.reliability="SMART unavailable";}}}}
#endif
 if(stop)throw runtime_error("Cancelled");
 if(r.disks.empty())r.errors.push_back("No visible supported disk records");
 return r;}
void write_new(const fs::path&p,const string&s){
#ifdef _WIN32
 HANDLE h=CreateFileW(p.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);if(h==INVALID_HANDLE_VALUE)throw runtime_error("Cannot create new output");DWORD n=0;BOOL ok=WriteFile(h,s.data(),DWORD(s.size()),&n,nullptr);CloseHandle(h);if(!ok||n!=s.size())throw runtime_error("Incomplete report; partial new file may remain");
#else
 int fd=open(p.c_str(),O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0600);if(fd<0)throw runtime_error("Cannot create new output");size_t n=0;while(n<s.size()){ssize_t z=write(fd,s.data()+n,s.size()-n);if(z<=0){close(fd);throw runtime_error("Incomplete report; partial new file may remain");}n+=size_t(z);}close(fd);
#endif
}
void require(bool b){if(!b)throw runtime_error("Synthetic check failed");}
void test(){Report r;r.platform="Windows";windows_parse(parse_json(R"({"disks":[{"size_bytes":1000000000,"media_type":"SSD","bus_type":"NVMe","health":"Healthy","operational":["OK","secret hostname"],"reliability_status":"reported","temperature_c":42,"wear_percent_used":3,"power_on_hours":120,"read_errors_uncorrected":0,"write_errors_uncorrected":1,"serial":"secret serial"},{"health":"unexpected","temperature_c":52}],"truncated":false})"),r);require(r.disks.size()==2);auto d=r.disks[0];require(d.temp==42&&d.wear==3);require(d.hours=="120"&&d.size=="1000000000");require(r.disks[1].health=="Unknown"&&!r.disks[1].temp);require(r.disks[0].ops[1]=="Unknown");require(json_report(r).find("secret")==string::npos);require(r.disks[0].health_source=="Windows PhysicalDisk");
 Disk sm;smart_parse(parse_json(R"({"smart_status":{"passed":false},"temperature":{"current":45},"nvme_smart_health_information_log":{"percentage_used":120,"power_on_hours":22,"media_errors":5,"critical_warning":4}})"),8,sm);require(sm.health=="SMART failed (reported)"&&sm.temp==45);require(sm.wear==120&&sm.media_errors=="5"&&sm.critical=="4"&&sm.reliability=="reported");smart_parse(parse_json(R"({"smart_status":{"passed":true}})"),1,sm);require(sm.reliability=="reported partial");
 bool bad=false;try{parse_json("{\"x\":1,\"x\":2}");}catch(...){bad=true;}require(bad);require(!uint_num(parse_json("1.5")));require(!real_num(parse_json("126"),-40,125));require(uint_num(parse_json("18446744073709551615"))=="18446744073709551615");
#ifndef _WIN32
 Report l;lsblk_parse(parse_json(R"({"blockdevices":[{"name":"sda","type":"disk","size":512,"rota":true,"tran":"sata"},{"name":"../bad","type":"disk"},{"name":"sda1","type":"part"}]})"),l,"/nonexistent");require(l.disks.size()==1&&l.disks[0].media=="HDD (rotational flag)"&&!l.disks[0].temp);require(json_report(l).find("sda")==string::npos);
 char tmpl[]="/tmp/drivehealth-fixture-XXXXXX";char* base=mkdtemp(tmpl);require(base!=nullptr);fs::path root(base);try{
 fs::create_directories(root/"sda/queue");fs::create_directories(root/"sda/device/hwmon/hwmon0");{ofstream f(root/"sda/size");f<<"2048";}{ofstream f(root/"sda/queue/rotational");f<<"0";}{ofstream f(root/"sda/device/hwmon/hwmon0/name");f<<"drivetemp";}{ofstream f(root/"sda/device/hwmon/hwmon0/temp1_input");f<<"42000";}
 Report fixture;sysfs_inventory(fixture,root);require(fixture.disks.size()==1&&fixture.disks[0].size=="1048576"&&fixture.disks[0].temp==42&&fixture.disks[0].health=="Unknown");
 {ofstream f(root/"sda/device/hwmon/hwmon0/name");f<<"coretemp";}require(!temp_sys(root,"sda"));
 }catch(...){fs::remove_all(root);throw;}fs::remove_all(root);
#endif
 cout<<"Synthetic disk inventory/SMART/JSON/privacy checks passed\n";
}
#ifdef _WIN32
namespace gui {
 HWND mainw,output,scan,cancel,savebtn,status;thread worker;atomic<bool> stop{false},done{false};optional<Report> current,next;string failure;
 void begin(){if(worker.joinable())return;stop=false;done=false;failure.clear();current.reset();next.reset();SetWindowTextW(output,L"");EnableWindow(scan,FALSE);EnableWindow(cancel,TRUE);EnableWindow(savebtn,FALSE);SetWindowTextW(status,L"Reading OS-reported evidence ...");worker=thread([]{try{next=inventory(false,stop);}catch(const exception&e){failure=e.what();}done=true;});}
 void finish(){if(!done||!worker.joinable())return;worker.join();done=false;EnableWindow(scan,TRUE);EnableWindow(cancel,FALSE);if(next){current=std::move(next);string cr;for(char c:plain(*current)){if(c=='\n')cr+='\r';cr+=c;}SetWindowTextW(output,wide(cr).c_str());EnableWindow(savebtn,TRUE);SetWindowTextW(status,L"Inventory ready / unknown means unknown");}else SetWindowTextW(status,wide(failure).c_str());}
 HWND control(const wchar_t*cls,const wchar_t*label,DWORD style,int id){HWND h=CreateWindowExW(0,cls,label,WS_CHILD|WS_VISIBLE|style,0,0,0,0,mainw,(HMENU)(INT_PTR)id,GetModuleHandleW(nullptr),nullptr);SendMessageW(h,WM_SETFONT,(WPARAM)GetStockObject(DEFAULT_GUI_FONT),TRUE);return h;}
 LRESULT CALLBACK proc(HWND h,UINT msg,WPARAM wp,LPARAM lp){switch(msg){case WM_CREATE:mainw=h;scan=control(L"BUTTON",L"Inspect disks",BS_PUSHBUTTON,1);cancel=control(L"BUTTON",L"Cancel",BS_PUSHBUTTON,2);savebtn=control(L"BUTTON",L"Export redacted",BS_PUSHBUTTON,3);status=control(L"STATIC",L"Read-only; no self tests, stress, repair or elevation.",SS_LEFT,4);output=control(L"EDIT",L"",WS_BORDER|WS_VSCROLL|ES_MULTILINE|ES_AUTOVSCROLL|ES_READONLY|ES_NOHIDESEL,5);EnableWindow(cancel,FALSE);EnableWindow(savebtn,FALSE);SetTimer(h,1,80,nullptr);return 0;
 case WM_SIZE:{int w=LOWORD(lp),height=HIWORD(lp);MoveWindow(scan,12,12,125,28,TRUE);MoveWindow(cancel,145,12,80,28,TRUE);MoveWindow(savebtn,233,12,135,28,TRUE);MoveWindow(status,12,48,max(60,w-24),25,TRUE);MoveWindow(output,12,77,max(60,w-24),max(60,height-89),TRUE);return 0;}
 case WM_COMMAND:if(LOWORD(wp)==1)begin();else if(LOWORD(wp)==2)stop=true;else if(LOWORD(wp)==3&&current){wchar_t filename[32768]{};OPENFILENAMEW ofn{};ofn.lStructSize=sizeof(ofn);ofn.hwndOwner=h;ofn.lpstrFilter=L"JSON Files\0*.json\0\0";ofn.lpstrFile=filename;ofn.nMaxFile=32768;ofn.lpstrDefExt=L"json";ofn.Flags=OFN_PATHMUSTEXIST|OFN_NOCHANGEDIR;if(GetSaveFileNameW(&ofn))try{write_new(fs::path(filename),json_report(*current));SetWindowTextW(status,L"Redacted report exported");}catch(const exception&e){MessageBoxW(h,wide(e.what()).c_str(),L"Export",MB_OK|MB_ICONERROR);}}return 0;
 case WM_TIMER:finish();return 0;case WM_DESTROY:stop=true;if(worker.joinable())worker.join();PostQuitMessage(0);return 0;}return DefWindowProcW(h,msg,wp,lp);}
 int launch(){WNDCLASSW c{};c.lpfnWndProc=proc;c.hInstance=GetModuleHandleW(nullptr);c.lpszClassName=L"DriveHealthNative";c.hCursor=LoadCursor(nullptr,IDC_ARROW);c.hbrBackground=(HBRUSH)(COLOR_WINDOW+1);RegisterClassW(&c);HWND h=CreateWindowW(c.lpszClassName,L"DriveHealth — OS reported evidence (read only)",WS_OVERLAPPEDWINDOW|WS_VISIBLE,CW_USEDEFAULT,CW_USEDEFAULT,960,680,nullptr,nullptr,c.hInstance,nullptr);if(!h)return 1;MSG m;while(GetMessageW(&m,nullptr,0,0)>0){TranslateMessage(&m);DispatchMessageW(&m);}return 0;}
}
#endif
int main(int argc,char**argv){try{string action=argc>1?argv[1]:"gui";if(action=="--self-test"){test();return 0;}if(action=="--version"){cout<<"DriveHealth native 0.2.0\n";return 0;}if(action=="--help"){cout<<"DriveHealth inspect [--smart] [--json] [--output new.json] | gui | --self-test\n";return 0;}if(action=="gui"||action=="--gui"){
#ifdef _WIN32
 return gui::launch();
#else
 throw runtime_error("Native GUI is Windows-only");
#endif
 }
 if(action!="inspect")throw runtime_error("Unknown command");
 bool smart=false,asjson=false;optional<fs::path>out;for(int i=2;i<argc;i++){string a=argv[i];if(a=="--smart")smart=true;else if(a=="--json")asjson=true;else if(a=="--output"&&i+1<argc)out=fs::u8path(argv[++i]);else throw runtime_error("Unknown option or missing output path");}if(smart)cerr<<"Opt-in read-only SMART query; standby guard may not prevent wake.\n";atomic<bool>stop{false};auto r=inventory(smart,stop);if(out)write_new(*out,json_report(r));cout<<(asjson?json_report(r):plain(r));return 0;}catch(const exception&e){cerr<<"DriveHealth: "<<e.what()<<"\n";return 2;}}
