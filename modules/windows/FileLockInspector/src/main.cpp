#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <map>
#include <optional>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>
#ifdef _WIN32
#include <windows.h>
#include <restartmanager.h>
#include <tlhelp32.h>
#include <commdlg.h>
#else
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <fcntl.h>
#include <unistd.h>
#endif
using namespace std;
namespace fs=std::filesystem;
using U=uint64_t;
struct Identity{U device,inode;};
bool operator==(Identity a,Identity b){return a.device==b.device&&a.inode==b.inode;}
struct Evidence{optional<U>pid;string name="Unknown",source="unavailable";vector<string>evidence;optional<size_t>matching_fds;};
struct Report{string path,platform,backend;vector<Evidence>matches;vector<string>notes;size_t processes=0,fds=0,inaccessible=0;bool complete=true,cancelled=false;};
string clean(string s){string out;for(unsigned char c:s)if(c>=32&&c!=127&&out.size()<180)out+=char(c);return out;}
string leaf(string s){auto p=s.find_last_of("/\\");return clean(p==string::npos?s:s.substr(p+1));}
bool digits(const string&s){return !s.empty()&&all_of(s.begin(),s.end(),[](char c){return c>='0'&&c<='9';});}
U parse_u(const string&s,int radix=10){if(s.empty()||(radix==10&&!digits(s)))throw runtime_error("invalid number");size_t n;U x=stoull(s,&n,radix);if(n!=s.size())throw runtime_error("invalid number");return x;}
string valid_utf8(const string&s){string out;for(size_t i=0;i<s.size();){unsigned c=(unsigned char)s[i];if(c<128){out+=char(c);i++;continue;}size_t len=c>=0xc2&&c<=0xdf?2:c>=0xe0&&c<=0xef?3:c>=0xf0&&c<=0xf4?4:0;bool ok=len&&i+len<=s.size();if(ok){unsigned b=(unsigned char)s[i+1];if((c==0xe0&&b<0xa0)||(c==0xed&&b>=0xa0)||(c==0xf0&&b<0x90)||(c==0xf4&&b>=0x90))ok=false;for(size_t j=1;j<len;j++)if(((unsigned char)s[i+j]&0xc0)!=0x80)ok=false;}if(ok){out.append(s,i,len);i+=len;}else{out+="\xef\xbf\xbd";i++;}}return out;}
string quote(const string&s){ostringstream out;out<<"\"";for(unsigned char c:valid_utf8(s)){if(c=='"'||c=='\\')out<<'\\'<<char(c);else if(c<32)out<<"\\u"<<hex<<setw(4)<<setfill('0')<<int(c)<<dec;else out<<char(c);}out<<"\"";return out.str();}
string json(const Report&r){ostringstream s;s<<"{\"path\":"<<quote(r.path)<<",\"platform\":"<<quote(r.platform)<<",\"backend\":"<<quote(r.backend)<<",\"matches\":[";bool first=true;for(auto&m:r.matches){if(!first)s<<",";first=false;s<<"{\"pid\":"<<(m.pid?to_string(*m.pid):"null")<<",\"name\":"<<quote(m.name)<<",\"name_source\":"<<quote(m.source)<<",\"evidence\":[";bool e=true;for(auto&x:m.evidence){if(!e)s<<",";e=false;s<<quote(x);}s<<"],\"matching_fds\":"<<(m.matching_fds?to_string(*m.matching_fds):"null")<<"}";}s<<"],\"notes\":[";first=true;for(auto&n:r.notes){if(!first)s<<",";first=false;s<<quote(n);}s<<"],\"scanned_processes\":"<<r.processes<<",\"scanned_fds\":"<<r.fds<<",\"inaccessible\":"<<r.inaccessible<<",\"complete\":"<<(r.complete?"true":"false")<<",\"cancelled\":"<<(r.cancelled?"true":"false")<<"}\n";return s.str();}
string plain(const Report&r){ostringstream s;s<<"File: "<<quote(r.path)<<"\nBackend: "<<r.platform<<" / "<<r.backend<<"\nEvidence rows: "<<r.matches.size()<<" | "<<(r.complete?"finished in available scope":"INCOMPLETE")<<"\n";for(auto&m:r.matches){s<<"PID "<<(m.pid?to_string(*m.pid):"unknown")<<" | "<<m.name<<" ("<<m.source<<")\n";for(auto&x:m.evidence)s<<"  "<<x<<"\n";if(m.matching_fds)s<<"  Matching descriptors: "<<*m.matching_fds<<"\n";}if(r.matches.empty())s<<"No observed matching evidence; this does NOT prove the file is unlocked.\n";for(auto&n:r.notes)s<<"Note: "<<n<<"\n";s<<"No files or processes modified.\n";return s.str();}
vector<pair<optional<U>,string>> parse_locks(const string&raw,U major,U minor,U inode){vector<pair<optional<U>,string>>rows;istringstream in(raw);string line;while(getline(in,line)){istringstream words(line);vector<string>f;string v;while(words>>v)f.push_back(v);if(f.size()<8)continue;size_t p=1;bool waiting=f[p]=="->";if(waiting)p++;if(f.size()<p+7)continue;try{string id=f[p+4];size_t a=id.find(':'),b=id.find(':',a+1);if(a==string::npos||b==string::npos)continue;if(parse_u(id.substr(0,a),16)!=major||parse_u(id.substr(a+1,b-a-1),16)!=minor||parse_u(id.substr(b+1))!=inode)continue;optional<U>pid;if(digits(f[p+3])&&parse_u(f[p+3])>0)pid=parse_u(f[p+3]);string desc=(waiting?"Waiting lock request: ":"Kernel lock table: ")+clean(f[p]+" "+f[p+1]+" "+f[p+2]);rows.push_back({pid,desc});}catch(...){}}
 return rows;}
void add(Evidence&r,string s){if(find(r.evidence.begin(),r.evidence.end(),s)==r.evidence.end())r.evidence.push_back(std::move(s));}
#ifdef _WIN32
string utf8(const wchar_t* s){int n=WideCharToMultiByte(CP_UTF8,0,s,-1,nullptr,0,nullptr,nullptr);if(n<=0)return {};vector<char>b(n);WideCharToMultiByte(CP_UTF8,0,s,-1,b.data(),n,nullptr,nullptr);return string(b.data());}
wstring wide(const string&s){int n=MultiByteToWideChar(CP_UTF8,0,s.data(),int(s.size()),nullptr,0);if(n<=0)return {};wstring out(n,L'\0');MultiByteToWideChar(CP_UTF8,0,s.data(),int(s.size()),out.data(),n);return out;}
Identity selected(const fs::path&p){if(p.filename().native().find(L':')!=wstring::npos)throw runtime_error("Alternate streams are not supported");auto root=p.root_path();if(root.empty()||p.native().rfind(L"\\\\",0)==0||GetDriveTypeW(root.c_str())==DRIVE_REMOTE)throw runtime_error("Select a local non-network path");for(auto q=p.parent_path();!q.empty();q=q.parent_path()){DWORD attr=GetFileAttributesW(q.c_str());if(attr==INVALID_FILE_ATTRIBUTES||(attr&FILE_ATTRIBUTE_REPARSE_POINT)||!(attr&FILE_ATTRIBUTE_DIRECTORY))throw runtime_error("Parent directory unavailable or linked");if(q==q.root_path())break;}
 DWORD attr=GetFileAttributesW(p.c_str());if(attr==INVALID_FILE_ATTRIBUTES||(attr&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT)))throw runtime_error("Select regular file, not link or directory");HANDLE h=CreateFileW(p.c_str(),0,FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,nullptr,OPEN_EXISTING,FILE_FLAG_OPEN_REPARSE_POINT,nullptr);if(h==INVALID_HANDLE_VALUE)throw runtime_error("Selected metadata unavailable");BY_HANDLE_FILE_INFORMATION b{};BOOL ok=GetFileInformationByHandle(h,&b)&&GetFileType(h)==FILE_TYPE_DISK;CloseHandle(h);if(!ok||(b.dwFileAttributes&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT)))throw runtime_error("Selected metadata invalid");return {b.dwVolumeSerialNumber,(U(b.nFileIndexHigh)<<32)|b.nFileIndexLow};}
U filetime(FILETIME x){return (U(x.dwHighDateTime)<<32)|x.dwLowDateTime;}
string verified_name(const RM_UNIQUE_PROCESS&p,const map<DWORD,string>&names,U captured){auto it=names.find(p.dwProcessId);if(it==names.end()||filetime(p.ProcessStartTime)>captured)return {};HANDLE h=OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION,FALSE,p.dwProcessId);if(!h)return {};FILETIME c,e,k,u;BOOL ok=GetProcessTimes(h,&c,&e,&k,&u);CloseHandle(h);return ok&&filetime(c)==filetime(p.ProcessStartTime)?it->second:"";}
Report scan_windows(const fs::path&p,atomic<bool>&stop){Report r{};r.path=p.u8string();r.platform="Windows";r.backend="Restart Manager";r.notes={"Restart Manager reports selected resource usage, not proof of an exclusive lock.","Names use Toolhelp executable basenames only with matched PID start time; otherwise unknown.","Only StartSession, RegisterResources, GetList and EndSession; no shutdown or restart.","Restricted resources and changing processes may be invisible."};
 auto cancelled=[&](){if(stop){r.complete=false;r.cancelled=true;return true;}return false;};
 DWORD handle=0;WCHAR key[CCH_RM_SESSION_KEY+1]{};if(cancelled())return r;DWORD code=RmStartSession(&handle,0,key);if(code!=ERROR_SUCCESS){r.complete=false;r.notes.push_back("Restart Manager session unavailable: "+to_string(code));return r;}
 struct Session{DWORD h;~Session(){RmEndSession(h);}}guard{handle};
 if(cancelled())return r;LPCWSTR paths[]={p.c_str()};code=RmRegisterResources(handle,1,paths,0,nullptr,0,nullptr);if(code!=ERROR_SUCCESS){r.complete=false;r.notes.push_back("Register selected file failed: "+to_string(code));return r;}
 UINT cap=0;bool finished=false;for(int tries=0;tries<5&&!cancelled();tries++){UINT needed=0,count=cap;DWORD reason=0;vector<RM_PROCESS_INFO>rows(cap);code=RmGetList(handle,&needed,&count,cap?rows.data():nullptr,&reason);
 if(code==ERROR_MORE_DATA){cap=max(cap+1,needed);if(cap>4096){r.complete=false;r.notes.push_back("Result capacity exceeded");finished=true;break;}continue;}
 if(code!=ERROR_SUCCESS||count>cap){r.complete=false;r.notes.push_back("List query unavailable: "+to_string(code));finished=true;break;}
 if(reason)r.notes.push_back("Restart Manager reported reboot-related resource flags; no action taken.");
 FILETIME captured{};GetSystemTimeAsFileTime(&captured);map<DWORD,string>names;HANDLE snap=CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS,0);if(snap!=INVALID_HANDLE_VALUE){PROCESSENTRY32W e{};e.dwSize=sizeof(e);if(Process32FirstW(snap,&e))do{if(names.size()>=10000)break;names[e.th32ProcessID]=leaf(utf8(e.szExeFile));}while(Process32NextW(snap,&e));CloseHandle(snap);}
 set<pair<DWORD,U>>seen;for(UINT i=0;i<count&&!cancelled();i++){auto&x=rows[i].Process;if(!x.dwProcessId||!seen.insert({x.dwProcessId,filetime(x.ProcessStartTime)}).second)continue;Evidence e;e.pid=x.dwProcessId;e.name=verified_name(x,names,filetime(captured));if(e.name.empty())e.name="Unknown";else e.source="Executable basename (PID start checked)";e.evidence={"Restart Manager: selected resource in use"};r.matches.push_back(std::move(e));}finished=true;break;}
 if(!finished&&!r.cancelled){r.complete=false;r.notes.push_back("Restart Manager list changed repeatedly");}return r;
}
#else
Identity selected(const fs::path&p){if(p.string().rfind("//",0)==0)throw runtime_error("Select a local file");for(auto q=p.parent_path();!q.empty();q=q.parent_path()){struct stat s{};if(lstat(q.c_str(),&s)||!S_ISDIR(s.st_mode))throw runtime_error("Parent directory unavailable or linked");if(q==q.root_path())break;}struct stat s{};if(lstat(p.c_str(),&s)||!S_ISREG(s.st_mode))throw runtime_error("Select regular file, not link or directory");return {U(s.st_dev),U(s.st_ino)};}
string proc_name(const fs::path&root,U pid){ifstream f(root/to_string(pid)/"comm",ios::binary);char b[256];f.read(b,sizeof b);return leaf(string(b,size_t(f.gcount())));}
Report scan_linux(const fs::path&p,Identity id,double seconds,size_t maxfds,atomic<bool>&stop,const fs::path&proc="/proc"){
 Report r{};r.path=p.u8string();r.platform="Linux";r.backend="proc fd + lock table";r.notes={"Exact device/inode descriptor matches are usage evidence, not proof of exclusive lock.","Kernel locks may include waiting requests.","Only matching process comm names read; no command lines, environment, process memory or file contents.","Restricted descriptors, mmap-only use, namespaces and other lock mechanisms may be invisible."};auto end=chrono::steady_clock::now()+chrono::duration<double>(seconds);map<optional<U>,Evidence> matches;
 auto stopped=[&](){if(stop){r.cancelled=true;r.complete=false;return true;}if(chrono::steady_clock::now()>=end){r.complete=false;return true;}return false;};
 auto get=[&](optional<U>pid)->Evidence&{auto it=matches.find(pid);if(it!=matches.end())return it->second;Evidence e;e.pid=pid;if(pid){e.matching_fds=0;e.name=proc_name(proc,*pid);if(e.name.empty())e.name="Unknown";else e.source="proc comm (process label)";}else{e.name="Unattributed lock";e.source="kernel lock table";}return matches.emplace(pid,std::move(e)).first->second;};
 error_code ec;for(fs::directory_iterator i(proc,ec),last;!ec&&i!=last;i.increment(ec)){if(stopped())break;string n=i->path().filename().string();if(!digits(n))continue;U pid;try{pid=parse_u(n);}catch(...){continue;}if(!pid)continue;if(r.processes>=4096){r.complete=false;r.notes.push_back("Process count limit reached");break;}r.processes++;
 error_code fd_error;for(fs::directory_iterator f(i->path()/"fd",fd_error),e;!fd_error&&f!=e;f.increment(fd_error)){if(stopped())break;if(r.fds>=maxfds){r.complete=false;break;}if(!digits(f->path().filename().string()))continue;r.fds++;struct stat s{};if(stat(f->path().c_str(),&s)){r.inaccessible++;r.complete=false;continue;}if(S_ISREG(s.st_mode)&&U(s.st_dev)==id.device&&U(s.st_ino)==id.inode){auto&evi=get(pid);++*evi.matching_fds;add(evi,"Open descriptor for exact inode");}}
 if(fd_error){r.inaccessible++;r.complete=false;}if(r.fds>=maxfds){r.complete=false;r.notes.push_back("Descriptor count limit reached");break;}}
 if(ec){r.complete=false;r.notes.push_back("Process metadata directory unavailable");}
 if(!stopped()){ifstream f(proc/"locks",ios::binary);if(!f){r.complete=false;r.notes.push_back("Kernel lock table unavailable");}else{string raw(1024*1024+1,'\0');f.read(raw.data(),raw.size());raw.resize(size_t(f.gcount()));if(raw.size()>1024*1024){r.complete=false;r.notes.push_back("Lock table budget exceeded");raw.resize(1024*1024);auto p=raw.find_last_of('\n');raw.resize(p==string::npos?0:p+1);}for(auto&row:parse_locks(raw,major(dev_t(id.device)),minor(dev_t(id.device)),id.inode)){if(stopped())break;add(get(row.first),row.second);}}}
 if(r.inaccessible)r.notes.push_back("Some metadata inaccessible or changed during scan");
 if(r.cancelled)r.notes.push_back("Inspection cancelled");else if(chrono::steady_clock::now()>=end)r.notes.push_back("Scan time limit reached");for(auto&[pid,e]:matches)r.matches.push_back(std::move(e));return r;
}
#endif
Report inspect(fs::path p,double seconds,size_t fds,atomic<bool>&stop){if(!isfinite(seconds)||seconds<.1||seconds>60||fds<1||fds>1000000)throw runtime_error("Scan limits outside supported bounds");for(const auto& part:p)if(part=="..")throw runtime_error("Parent traversal in selected path unsupported");p=fs::absolute(p).lexically_normal();Identity id=selected(p);
#ifdef _WIN32
 auto r=scan_windows(p,stop);
#else
 auto r=scan_linux(p,id,seconds,fds,stop);
#endif
 try{if(!(selected(p)==id)){r.complete=false;r.notes.push_back("Selected path identity changed");}}catch(...){r.complete=false;r.notes.push_back("Selected path no longer available");}
 return r;
}
void write_new(const fs::path&p,const string&s){
#ifdef _WIN32
 HANDLE h=CreateFileW(p.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);if(h==INVALID_HANDLE_VALUE)throw runtime_error("Cannot create new output");DWORD n=0;BOOL ok=WriteFile(h,s.data(),DWORD(s.size()),&n,nullptr);CloseHandle(h);if(!ok||n!=s.size())throw runtime_error("Incomplete report; partial new file may remain");
#else
 int fd=open(p.c_str(),O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0600);if(fd<0)throw runtime_error("Cannot create new output");size_t n=0;while(n<s.size()){ssize_t z=write(fd,s.data()+n,s.size()-n);if(z<=0){close(fd);throw runtime_error("Incomplete report; partial new file may remain");}n+=size_t(z);}close(fd);
#endif
}
void require(bool b){if(!b)throw runtime_error("Synthetic check failed");}
void test(){auto rows=parse_locks("1: POSIX ADVISORY WRITE 123 08:02:42 0 EOF\n2: -> FLOCK ADVISORY READ 99 08:02:42 0 EOF\n3: OFDLCK ADVISORY WRITE -1 08:02:42 0 EOF\n4: POSIX ADVISORY READ 123 08:03:42 0 EOF\n",8,2,42);
 require(rows.size()==3);require(rows[0].first==123);require(rows[1].second.find("Waiting")!=string::npos);require(!rows[2].first);require(leaf("C:\\private\\app.exe")=="app.exe");Evidence e;add(e,"one");add(e,"one");require(e.evidence.size()==1);Report r{};require(plain(r).find("does NOT prove")!=string::npos);
#ifndef _WIN32
 char tmpl[]="/tmp/filelock-fixture-XXXXXX";char* base=mkdtemp(tmpl);require(base!=nullptr);fs::path root(base);
 try{auto target=root/"selected.txt";{ofstream f(target);f<<"synthetic";}
 auto identity=selected(target);fs::create_directories(root/"proc/123/fd");{ofstream f(root/"proc/123/comm");f<<"fixture-name";}
 fs::create_symlink(target,root/"proc/123/fd/7");{ofstream f(root/"proc/locks");f<<"1: POSIX ADVISORY WRITE 123 "<<hex<<major(dev_t(identity.device))<<":"<<minor(dev_t(identity.device))<<dec<<":"<<identity.inode<<" 0 EOF\n";}
 atomic<bool> stop{false};auto report=scan_linux(target,identity,1,100,stop,root/"proc");require(report.matches.size()==1&&report.matches[0].matching_fds==1&&report.matches[0].evidence.size()==2);require(report.matches[0].name=="fixture-name");
 bool denied=false;try{selected(root/"proc/123/fd/7");}catch(...){denied=true;}require(denied);
 }catch(...){fs::remove_all(root);throw;}fs::remove_all(root);
#endif
 cout<<"Synthetic lock table/identity/evidence and fixture checks passed\n";
}
#ifdef _WIN32
namespace gui {
 HWND mainw,pathlabel,output,choose,scan,cancel,savebtn,status;thread worker;atomic<bool> stop{false},done{false};optional<Report> current,next;string failure;fs::path selected_path;
 void begin(){if(worker.joinable()||selected_path.empty())return;stop=false;done=false;failure.clear();current.reset();next.reset();SetWindowTextW(output,L"");EnableWindow(scan,FALSE);EnableWindow(choose,FALSE);EnableWindow(savebtn,FALSE);EnableWindow(cancel,TRUE);SetWindowTextW(status,L"Inspecting metadata ...");worker=thread([]{try{next=inspect(selected_path,5,100000,stop);}catch(const exception&e){failure=e.what();}done=true;});}
 void finish(){if(!done||!worker.joinable())return;worker.join();done=false;EnableWindow(scan,TRUE);EnableWindow(choose,TRUE);EnableWindow(cancel,FALSE);if(next){current=std::move(next);string cr;for(char c:plain(*current)){if(c=='\n')cr+='\r';cr+=c;}SetWindowTextW(output,wide(cr).c_str());EnableWindow(savebtn,TRUE);SetWindowTextW(status,current->complete?L"Finished in available scope":L"Partial / unknown visibility");}else SetWindowTextW(status,wide(failure).c_str());}
 HWND control(const wchar_t*cls,const wchar_t*label,DWORD style,int id){HWND h=CreateWindowExW(0,cls,label,WS_CHILD|WS_VISIBLE|style,0,0,0,0,mainw,(HMENU)(INT_PTR)id,GetModuleHandleW(nullptr),nullptr);SendMessageW(h,WM_SETFONT,(WPARAM)GetStockObject(DEFAULT_GUI_FONT),TRUE);return h;}
 LRESULT CALLBACK proc(HWND h,UINT msg,WPARAM wp,LPARAM lp){switch(msg){case WM_CREATE:mainw=h;choose=control(L"BUTTON",L"Choose local file",BS_PUSHBUTTON,1);scan=control(L"BUTTON",L"Inspect",BS_PUSHBUTTON,2);cancel=control(L"BUTTON",L"Cancel",BS_PUSHBUTTON,3);savebtn=control(L"BUTTON",L"Export local JSON",BS_PUSHBUTTON,4);pathlabel=control(L"STATIC",L"No file selected",SS_LEFT,5);status=control(L"STATIC",L"Read-only; no process control or file contents.",SS_LEFT,6);output=control(L"EDIT",L"",WS_BORDER|WS_VSCROLL|ES_MULTILINE|ES_AUTOVSCROLL|ES_READONLY|ES_NOHIDESEL,7);EnableWindow(scan,!selected_path.empty());if(!selected_path.empty())SetWindowTextW(pathlabel,selected_path.c_str());EnableWindow(cancel,FALSE);EnableWindow(savebtn,FALSE);SetTimer(h,1,80,nullptr);return 0;
 case WM_SIZE:{int w=LOWORD(lp),height=HIWORD(lp);MoveWindow(choose,12,12,135,28,TRUE);MoveWindow(scan,155,12,80,28,TRUE);MoveWindow(cancel,243,12,80,28,TRUE);MoveWindow(savebtn,331,12,135,28,TRUE);MoveWindow(pathlabel,12,48,max(60,w-24),25,TRUE);MoveWindow(status,12,76,max(60,w-24),25,TRUE);MoveWindow(output,12,104,max(60,w-24),max(60,height-116),TRUE);return 0;}
 case WM_COMMAND:if(LOWORD(wp)==1){wchar_t filename[32768]{};OPENFILENAMEW ofn{};ofn.lStructSize=sizeof(ofn);ofn.hwndOwner=h;ofn.lpstrFilter=L"All files\0*.*\0\0";ofn.lpstrFile=filename;ofn.nMaxFile=32768;ofn.Flags=OFN_FILEMUSTEXIST|OFN_PATHMUSTEXIST|OFN_NOCHANGEDIR;if(GetOpenFileNameW(&ofn)){selected_path=fs::path(filename);SetWindowTextW(pathlabel,filename);current.reset();SetWindowTextW(output,L"");EnableWindow(savebtn,FALSE);EnableWindow(scan,TRUE);}}
 else if(LOWORD(wp)==2)begin();else if(LOWORD(wp)==3)stop=true;else if(LOWORD(wp)==4&&current){if(MessageBoxW(h,L"Report contains selected path and matching process names/PIDs. Export locally?",L"Privacy",MB_YESNO)!=IDYES)return 0;wchar_t filename[32768]{};OPENFILENAMEW ofn{};ofn.lStructSize=sizeof(ofn);ofn.hwndOwner=h;ofn.lpstrFilter=L"JSON Files\0*.json\0\0";ofn.lpstrFile=filename;ofn.nMaxFile=32768;ofn.lpstrDefExt=L"json";ofn.Flags=OFN_PATHMUSTEXIST|OFN_NOCHANGEDIR;if(GetSaveFileNameW(&ofn))try{write_new(fs::path(filename),json(*current));SetWindowTextW(status,L"New local report exported");}catch(const exception&e){MessageBoxW(h,wide(e.what()).c_str(),L"Export",MB_OK|MB_ICONERROR);}}return 0;
 case WM_TIMER:finish();return 0;case WM_DESTROY:stop=true;if(worker.joinable())worker.join();PostQuitMessage(0);return 0;}return DefWindowProcW(h,msg,wp,lp);}
 int launch(fs::path p){selected_path=std::move(p);WNDCLASSW c{};c.lpfnWndProc=proc;c.hInstance=GetModuleHandleW(nullptr);c.lpszClassName=L"FileLockInspectorNative";c.hCursor=LoadCursor(nullptr,IDC_ARROW);c.hbrBackground=(HBRUSH)(COLOR_WINDOW+1);RegisterClassW(&c);HWND h=CreateWindowW(c.lpszClassName,L"FileLockInspector — selected file usage evidence",WS_OVERLAPPEDWINDOW|WS_VISIBLE,CW_USEDEFAULT,CW_USEDEFAULT,960,680,nullptr,nullptr,c.hInstance,nullptr);if(!h)return 1;MSG m;while(GetMessageW(&m,nullptr,0,0)>0){TranslateMessage(&m);DispatchMessageW(&m);}return 0;}
}
#endif
int main(int argc,char**argv){try{optional<fs::path>p,out;bool asjson=false,gui=false;double seconds=5;size_t fds=100000;for(int i=1;i<argc;i++){string a=argv[i];auto val=[&](){if(i+1==argc)throw runtime_error("Option value missing");return string(argv[++i]);};if(a=="--version"){cout<<"FileLockInspector native 0.2.0\n";return 0;}if(a=="--self-test"){test();return 0;}if(a=="--help"){cout<<"FileLockInspector file [--json] [--seconds 0.1..60] [--max-fds N] [--output new.json] [--gui]\n";return 0;}if(a=="--json")asjson=true;else if(a=="--seconds"){string s=val();size_t n;seconds=stod(s,&n);if(n!=s.size())throw runtime_error("Invalid seconds");}else if(a=="--max-fds")fds=size_t(parse_u(val()));else if(a=="--output")out=fs::u8path(val());else if(a=="--gui")gui=true;else if(a.rfind("--",0)==0||p)throw runtime_error("Unknown option or multiple files");else p=fs::u8path(a);}
 if(gui){
#ifdef _WIN32
 return gui::launch(p.value_or(fs::path{}));
#else
 throw runtime_error("Native GUI is Windows-only");
#endif
 }
 if(!p)throw runtime_error("Select a single local file or --gui");
 atomic<bool>stop{false};auto r=inspect(*p,seconds,fds,stop);if(out)write_new(*out,json(r));cout<<(asjson?json(r):plain(r));return 0;}catch(const exception&e){cerr<<"FileLockInspector: "<<e.what()<<"\n";return 2;}}
