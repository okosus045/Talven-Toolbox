#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <csignal>
#include <cstdint>
#include <ctime>
#include <filesystem>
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
#include <winsvc.h>
#include <commdlg.h>
#else
#include <fcntl.h>
#include <unistd.h>
#include <sys/wait.h>
#include <cerrno>
#endif
using namespace std;
namespace fs=std::filesystem;
using Clock=chrono::steady_clock;
volatile sig_atomic_t interrupted=0;
void signal_stop(int){interrupted=1;}
bool stopping(const atomic<bool>&s){return s.load()||interrupted!=0;}
struct State {string name,status,detail;};
struct Snapshot {string utc,backend;vector<State> services;};
struct Transition {string name,before,after,old_detail,new_detail;};
string lower(string s){for(char &c:s)if(c>='A'&&c<='Z')c=char(c+32);return s;}
string trim(string s){auto a=s.find_first_not_of(" \t\r\n"),b=s.find_last_not_of(" \t\r\n");return a==string::npos?"":s.substr(a,b-a+1);}
bool ends(const string&s,const string&t){return s.size()>=t.size()&&s.compare(s.size()-t.size(),t.size(),t)==0;}
vector<string> normalize(vector<string> names,bool win){if(names.empty()||names.size()>16)throw runtime_error("Select 1–16 explicit service names");set<string>seen;for(auto &n:names){n=trim(n);static const regex w("[A-Za-z0-9_][A-Za-z0-9_.@ $-]{0,119}"),l("[A-Za-z0-9_][A-Za-z0-9_.@:-]{0,119}");if(!regex_match(n,win?w:l))throw runtime_error("Invalid service name");if(!win&&!ends(n,".service")){for(string x:{".socket",".timer",".target",".mount",".path",".slice",".scope",".device",".swap",".automount"})if(ends(n,x))throw runtime_error("Only .service units supported");n+=".service";}if(!win&&n.find("@.service")!=string::npos)throw runtime_error("Select actual instance, not template");if(!seen.insert(win?lower(n):n).second)throw runtime_error("Duplicate service name");}return names;}
void validate(double interval,int samples){if(!isfinite(interval)||interval<5||interval>3600||samples<1||samples>240)throw runtime_error("Interval 5–3600 seconds, samples 1–240");}
string utc(){time_t t=time(nullptr);tm out{};
#ifdef _WIN32
 gmtime_s(&out,&t);
#else
 gmtime_r(&t,&out);
#endif
 char buf[40];strftime(buf,sizeof buf,"%Y-%m-%dT%H:%M:%SZ",&out);return buf;}
string quote(const string&s){ostringstream out;out<<"\"";for(unsigned char c:s){if(c=='"'||c=='\\')out<<'\\'<<char(c);else if(c<32)out<<"\\u"<<hex<<setw(4)<<setfill('0')<<int(c)<<dec;else out<<char(c);}out<<"\"";return out.str();}
State parse_linux(string name,const string&data,int code){
 map<string,string>f;istringstream in(data);string line;while(getline(in,line)){auto p=line.find('=');if(p!=string::npos){string key=line.substr(0,p);if(key=="LoadState"||key=="ActiveState"||key=="SubState")f[key]=trim(line.substr(p+1));}}
 string t=lower(data);if(t.find("access denied")!=string::npos||t.find("permission denied")!=string::npos||t.find("authentication is required")!=string::npos||t.find("not authorized")!=string::npos)return {name,"permission_denied","backend_query_denied"};
 if(f["LoadState"]=="not-found"||(t.find("could not be found")!=string::npos&&t.find("unit ")!=string::npos))return {name,"missing","unit_not_found"};
 if(code!=0)return {name,"unavailable","backend_query_failed"};
 static const set<string> loads={"loaded","not-found","bad-setting","error","masked","merged","stub"},active={"active","reloading","inactive","failed","activating","deactivating","maintenance","refreshing"},subs={"dead","start-pre","start","start-post","running","exited","reload","reload-signal","reload-notify","stop","stop-watchdog","stop-sigterm","stop-sigkill","stop-post","final-watchdog","final-sigterm","final-sigkill","failed","auto-restart","auto-restart-queued","cleaning","dead-before-auto-restart","dead-resources-pinned","start-chown"};
 auto l=loads.count(f["LoadState"])?f["LoadState"]:"unknown",s=subs.count(f["SubState"])?f["SubState"]:"unknown",a=active.count(f["ActiveState"])?f["ActiveState"]:"unknown";return {name,a,l+"/"+s};
}
vector<Transition> transitions(const Snapshot&a,const Snapshot&b){vector<Transition>r;if(a.backend!=b.backend)return r;map<string,State>old;for(auto&s:a.services)old.emplace(s.name,s);for(auto&s:b.services){auto it=old.find(s.name);if(it!=old.end()&&(it->second.status!=s.status||it->second.detail!=s.detail))r.push_back({s.name,it->second.status,s.status,it->second.detail,s.detail});}return r;}
string json_history(const vector<Snapshot>&h,bool names=false){map<string,string>alias;ostringstream out;out<<"{\"schema\":1,\"snapshots\":[";bool first=true;for(auto&s:h){if(!first)out<<",";first=false;out<<"{\"captured_utc\":"<<quote(s.utc)<<",\"backend\":"<<quote(s.backend)<<",\"services\":[";bool f=true;for(auto&v:s.services){if(!f)out<<",";f=false;if(!alias.count(v.name)){auto n=alias.size()+1;alias.emplace(v.name,"service-"+to_string(n));}out<<"{\"service\":"<<quote(names?v.name:alias.at(v.name))<<",\"status\":"<<quote(v.status)<<",\"detail\":"<<quote(v.detail)<<"}";}out<<"]}";}out<<"]}\n";return out.str();}
string plain(const Snapshot&s,bool ru=false){ostringstream out;out<<s.utc<<" | "<<s.backend<<"\n";for(auto&x:s.services)out<<x.name<<" | "<<x.status<<" | "<<x.detail<<"\n";if(ru)out<<"Только чтение; состояния получены от системы.\n";return out.str();}
#ifdef _WIN32
string utf8(const wchar_t* s){int n=WideCharToMultiByte(CP_UTF8,0,s,-1,nullptr,0,nullptr,nullptr);if(n<=0)return {};vector<char>b(n);WideCharToMultiByte(CP_UTF8,0,s,-1,b.data(),n,nullptr,nullptr);return string(b.data());}
wstring wide(const string&s){int n=MultiByteToWideChar(CP_UTF8,0,s.data(),(int)s.size(),nullptr,0);if(n<=0)return {};wstring b(n,L'\0');MultiByteToWideChar(CP_UTF8,0,s.data(),(int)s.size(),b.data(),n);return b;}
string scm_state(DWORD x){switch(x){case SERVICE_RUNNING:return "running";case SERVICE_STOPPED:return "stopped";case SERVICE_START_PENDING:return "starting";case SERVICE_STOP_PENDING:return "stopping";case SERVICE_CONTINUE_PENDING:return "resuming";case SERVICE_PAUSE_PENDING:return "pausing";case SERVICE_PAUSED:return "paused";default:return "unknown";}}
State failure(string n,DWORD code){if(code==ERROR_SERVICE_DOES_NOT_EXIST)return {n,"missing","unit_not_found"};if(code==ERROR_ACCESS_DENIED)return {n,"permission_denied","backend_query_denied"};return {n,"unavailable","backend_query_failed"};}
Snapshot capture(const vector<string>&names,atomic<bool>&stop){Snapshot s{utc(),"windows-scm",{}};SC_HANDLE scm=OpenSCManagerW(nullptr,nullptr,SC_MANAGER_CONNECT);DWORD err=GetLastError();if(!scm){for(auto&n:names)s.services.push_back(failure(n,err));return s;}
 for(auto&n:names){if(stopping(stop))break;SC_HANDLE h=OpenServiceW(scm,wide(n).c_str(),SERVICE_QUERY_STATUS);if(!h){s.services.push_back(failure(n,GetLastError()));continue;}SERVICE_STATUS_PROCESS p{};DWORD needed=0;if(QueryServiceStatusEx(h,SC_STATUS_PROCESS_INFO,(LPBYTE)&p,sizeof(p),&needed))s.services.push_back({n,scm_state(p.dwCurrentState),"scm_status"});else s.services.push_back(failure(n,GetLastError()));CloseServiceHandle(h);}CloseServiceHandle(scm);return s;}
constexpr bool win=true;
#else
constexpr bool win=false;
optional<pair<string,int>> query(const string&name,atomic<bool>&stop){
 const char* exe=nullptr;for(const char*p:{"/usr/bin/systemctl","/bin/systemctl"})if(access(p,X_OK)==0){exe=p;break;}if(!exe)return {};
 int fd[2];if(pipe(fd)!=0)return {};pid_t child=fork();if(child<0){close(fd[0]);close(fd[1]);return {};}
 if(child==0){close(fd[0]);dup2(fd[1],STDOUT_FILENO);dup2(fd[1],STDERR_FILENO);close(fd[1]);int nullfd=open("/dev/null",O_RDONLY);if(nullfd>=0){dup2(nullfd,STDIN_FILENO);close(nullfd);}const char* args[]={exe,"--no-pager","show","--property=LoadState","--property=ActiveState","--property=SubState","--",name.c_str(),nullptr};const char* env[]={"LC_ALL=C","PATH=/usr/bin:/bin","SYSTEMD_PAGER=cat",nullptr};execve(exe,const_cast<char*const*>(args),const_cast<char*const*>(env));_exit(127);}
 close(fd[1]);fcntl(fd[0],F_SETFL,fcntl(fd[0],F_GETFL)|O_NONBLOCK);string out;auto end=Clock::now()+chrono::seconds(3);int status=0;bool finished=false,invalid=false,eof=false;
 while(!stopping(stop)&&Clock::now()<end){char b[4096];ssize_t n=read(fd[0],b,sizeof b);if(n>0){out.append(b,size_t(n));if(out.size()>65536){invalid=true;break;}}else if(n==0)eof=true;else if(errno!=EAGAIN&&errno!=EWOULDBLOCK&&errno!=EINTR){invalid=true;break;}
 if(!finished){auto result=waitpid(child,&status,WNOHANG);if(result==child)finished=true;else if(result<0&&errno!=EINTR){invalid=true;if(errno==ECHILD)finished=true;break;}}
 if(finished&&eof)break;
 this_thread::sleep_for(chrono::milliseconds(15));}
 close(fd[0]);if(!finished){kill(child,SIGKILL);while(waitpid(child,&status,0)<0&&errno==EINTR){}return {};}if(stopping(stop)||invalid||!eof||!WIFEXITED(status))return {};return pair<string,int>{out,WEXITSTATUS(status)};
}
Snapshot capture(const vector<string>&names,atomic<bool>&stop){Snapshot s{utc(),"systemd",{}};for(auto&n:names){if(stopping(stop))break;auto q=query(n,stop);s.services.push_back(q?parse_linux(n,q->first,q->second):State{n,"unavailable","backend_unavailable_or_timeout"});}return s;}
#endif
vector<Snapshot> monitor(vector<string>names,double interval,int samples,atomic<bool>&stop,void(*on_snapshot)(const Snapshot&)=nullptr){validate(interval,samples);names=normalize(move(names),win);vector<Snapshot>h;for(int i=0;i<samples&&!stopping(stop);i++){auto s=capture(names,stop);if(stopping(stop))break;h.push_back(move(s));if(on_snapshot)on_snapshot(h.back());if(i+1<samples){auto end=Clock::now()+chrono::duration<double>(interval);while(!stopping(stop)&&Clock::now()<end)this_thread::sleep_for(chrono::milliseconds(50));}}return h;}
void write_new(const fs::path&p,const string&s){
#ifdef _WIN32
 HANDLE h=CreateFileW(p.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);if(h==INVALID_HANDLE_VALUE)throw runtime_error("Cannot create new output");DWORD n=0;BOOL ok=WriteFile(h,s.data(),DWORD(s.size()),&n,nullptr);CloseHandle(h);if(!ok||n!=s.size())throw runtime_error("Incomplete output; partial file may remain");
#else
 int fd=open(p.c_str(),O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0600);if(fd<0)throw runtime_error("Cannot create new output");size_t n=0;while(n<s.size()){ssize_t z=write(fd,s.data()+n,s.size()-n);if(z<=0){close(fd);throw runtime_error("Incomplete output; partial file may remain");}n+=size_t(z);}close(fd);
#endif
}
void require(bool b){if(!b)throw runtime_error("Synthetic check failed");}
void test(){require(normalize({"demo"},false)[0]=="demo.service");for(string n:{"--bad","x.timer","x@.service","x;bad"}){bool bad=false;try{normalize({n},false);}catch(...){bad=true;}require(bad);}
 auto a=parse_linux("demo.service","LoadState=loaded\nActiveState=active\nSubState=running\n",0);require(a.status=="active"&&a.detail=="loaded/running");require(parse_linux("x","LoadState=not-found",1).status=="missing");require(parse_linux("x","Permission denied",1).status=="permission_denied");require(parse_linux("x","unknown secret",1).status=="unavailable");require(parse_linux("x","ActiveState=evil\nSubState=secret",0).detail=="unknown/unknown");
 Snapshot s{"2025-01-01","systemd",{a}},t=s;t.services[0].status="failed";require(transitions(s,t).size()==1);require(json_history({s,t}).find("demo.service")==string::npos);require(json_history({s,t},true).find("demo.service")!=string::npos);
 bool bad=false;try{validate(0,1);}catch(...){bad=true;}require(bad);
#ifdef _WIN32
 require(scm_state(SERVICE_START_PENDING)=="starting");require(scm_state(SERVICE_STOPPED)=="stopped");
#endif
 cout<<"Synthetic service validation, status, transitions and privacy checks passed\n";
}
#ifdef _WIN32
#include <mutex>
namespace gui {
 HWND mainw,output,namesbox,intervalbox,samplesbox,startbtn,stopbtn,savebtn,status;thread worker;atomic<bool> stop{false},done{false};vector<Snapshot> history,pending;mutex mu;string failure;
 string input(HWND h){int n=GetWindowTextLengthW(h);vector<wchar_t>b(n+1);GetWindowTextW(h,b.data(),n+1);return utf8(b.data());}
 void received(const Snapshot&s){lock_guard<mutex>lock(mu);pending.push_back(s);}
 void show(){ostringstream out;for(size_t i=0;i<history.size();i++){out<<plain(history[i]);if(i)for(auto&t:transitions(history[i-1],history[i]))out<<"  Transition: "<<t.name<<" "<<t.before<<" -> "<<t.after<<" ("<<t.old_detail<<" -> "<<t.new_detail<<")\n";out<<"\n";}string cr;for(char c:out.str()){if(c=='\n')cr+='\r';cr+=c;}SetWindowTextW(output,wide(cr).c_str());}
 void begin(){if(worker.joinable())return;vector<string>names;double v;int count;try{istringstream s(input(namesbox));string line;while(getline(s,line,','))if(!trim(line).empty())names.push_back(line);names=normalize(move(names),true);string a=input(intervalbox),b=input(samplesbox);size_t x,y;v=stod(a,&x);count=stoi(b,&y);if(x!=a.size()||y!=b.size())throw runtime_error("Invalid interval/sample number");validate(v,count);}catch(const exception&e){SetWindowTextW(status,wide(e.what()).c_str());return;}
 stop=false;done=false;failure.clear();history.clear();pending.clear();SetWindowTextW(output,L"");EnableWindow(startbtn,FALSE);EnableWindow(stopbtn,TRUE);EnableWindow(savebtn,FALSE);SetWindowTextW(status,L"Monitoring locally ...");worker=thread([names,v,count]{try{monitor(names,v,count,stop,received);}catch(const exception&e){failure=e.what();}done=true;});}
 void poll(){vector<Snapshot> batch;{lock_guard<mutex>lock(mu);batch.swap(pending);}if(!batch.empty()){history.insert(history.end(),batch.begin(),batch.end());show();}
 if(done&&worker.joinable()){worker.join();{lock_guard<mutex>lock(mu);history.insert(history.end(),pending.begin(),pending.end());pending.clear();}show();done=false;EnableWindow(startbtn,TRUE);EnableWindow(stopbtn,FALSE);EnableWindow(savebtn,!history.empty());SetWindowTextW(status,failure.empty()?L"Monitoring complete / stopped":wide(failure).c_str());}}
 HWND control(const wchar_t* cls,const wchar_t* label,DWORD style,int id){HWND h=CreateWindowExW(0,cls,label,WS_CHILD|WS_VISIBLE|style,0,0,0,0,mainw,(HMENU)(INT_PTR)id,GetModuleHandleW(nullptr),nullptr);SendMessageW(h,WM_SETFONT,(WPARAM)GetStockObject(DEFAULT_GUI_FONT),TRUE);return h;}
 LRESULT CALLBACK proc(HWND h,UINT msg,WPARAM wp,LPARAM lp){switch(msg){case WM_CREATE:mainw=h;namesbox=control(L"EDIT",L"",WS_BORDER|ES_AUTOHSCROLL,4);intervalbox=control(L"EDIT",L"5",WS_BORDER|ES_AUTOHSCROLL,5);samplesbox=control(L"EDIT",L"1",WS_BORDER|ES_AUTOHSCROLL,6);startbtn=control(L"BUTTON",L"Start",BS_PUSHBUTTON,1);stopbtn=control(L"BUTTON",L"Stop",BS_PUSHBUTTON,2);savebtn=control(L"BUTTON",L"Export redacted",BS_PUSHBUTTON,3);status=control(L"STATIC",L"Exact comma-separated service names / interval seconds / sample count",SS_LEFT,7);output=control(L"EDIT",L"",WS_BORDER|WS_VSCROLL|ES_MULTILINE|ES_AUTOVSCROLL|ES_READONLY|ES_NOHIDESEL,8);SendMessageW(output,EM_SETLIMITTEXT,5000000,0);EnableWindow(stopbtn,FALSE);EnableWindow(savebtn,FALSE);SetTimer(h,1,80,nullptr);return 0;
 case WM_SIZE:{int w=LOWORD(lp),height=HIWORD(lp);MoveWindow(status,12,10,max(100,w-24),25,TRUE);MoveWindow(namesbox,12,40,max(100,w-176),28,TRUE);MoveWindow(intervalbox,max(115,w-155),40,65,28,TRUE);MoveWindow(samplesbox,max(190,w-80),40,65,28,TRUE);MoveWindow(startbtn,12,76,80,28,TRUE);MoveWindow(stopbtn,100,76,80,28,TRUE);MoveWindow(savebtn,188,76,145,28,TRUE);MoveWindow(output,12,114,max(60,w-24),max(60,height-126),TRUE);return 0;}
 case WM_COMMAND:if(LOWORD(wp)==1)begin();else if(LOWORD(wp)==2)stop=true;else if(LOWORD(wp)==3&&!history.empty()){wchar_t filename[32768]{};OPENFILENAMEW ofn{};ofn.lStructSize=sizeof(ofn);ofn.hwndOwner=h;ofn.lpstrFilter=L"JSON Files\0*.json\0\0";ofn.lpstrFile=filename;ofn.nMaxFile=32768;ofn.lpstrDefExt=L"json";ofn.Flags=OFN_PATHMUSTEXIST|OFN_NOCHANGEDIR;if(GetSaveFileNameW(&ofn))try{write_new(fs::path(filename),json_history(history));SetWindowTextW(status,L"Redacted report exported");}catch(const exception&e){MessageBoxW(h,wide(e.what()).c_str(),L"Export",MB_OK|MB_ICONERROR);}}return 0;
 case WM_TIMER:poll();return 0;case WM_DESTROY:stop=true;if(worker.joinable())worker.join();PostQuitMessage(0);return 0;}return DefWindowProcW(h,msg,wp,lp);}
 int launch(){WNDCLASSW c{};c.lpfnWndProc=proc;c.hInstance=GetModuleHandleW(nullptr);c.lpszClassName=L"ServicePulseNative";c.hCursor=LoadCursor(nullptr,IDC_ARROW);c.hbrBackground=(HBRUSH)(COLOR_WINDOW+1);RegisterClassW(&c);HWND h=CreateWindowW(c.lpszClassName,L"ServicePulse — Native service monitoring (read only)",WS_OVERLAPPEDWINDOW|WS_VISIBLE,CW_USEDEFAULT,CW_USEDEFAULT,960,680,nullptr,nullptr,c.hInstance,nullptr);if(!h)return 1;MSG m;while(GetMessageW(&m,nullptr,0,0)>0){TranslateMessage(&m);DispatchMessageW(&m);}return 0;}
}
#endif
bool lang_ru=false;
void show_cli(const Snapshot&s){cout<<plain(s,lang_ru)<<flush;}
int main(int argc,char**argv){try{vector<string>names;int count=1;double interval=5;bool json=false,named=false;optional<fs::path>output;
 for(int i=1;i<argc;i++){string a=argv[i];auto val=[&](){if(i+1==argc)throw runtime_error("Option value missing");return string(argv[++i]);};if(a=="--version"){cout<<"ServicePulse native 0.2.0\n";return 0;}else if(a=="--self-test"){test();return 0;}else if(a=="--help"){cout<<"ServicePulse names ... [--interval 5..3600] [--samples 1..240] [--json] [--show-names] [--output new.json] [--gui]\n";return 0;}else if(a=="--interval"){string s=val();size_t n;interval=stod(s,&n);if(n!=s.size())throw runtime_error("Invalid interval");}else if(a=="--samples"){string s=val();size_t n;count=stoi(s,&n);if(n!=s.size())throw runtime_error("Invalid sample count");}else if(a=="--json")json=true;else if(a=="--show-names")named=true;else if(a=="--output")output=fs::u8path(val());else if(a=="--lang"){auto l=val();if(l!="en"&&l!="ru")throw runtime_error("Language en or ru");lang_ru=l=="ru";}else if(a=="--gui"){
#ifdef _WIN32
 return gui::launch();
#else
 throw runtime_error("Native GUI is Windows-only");
#endif
 }else if(a.rfind("--",0)==0)throw runtime_error("Unknown option: "+a);else names.push_back(a);}
 signal(SIGINT,signal_stop);atomic<bool> stop{false};auto h=monitor(names,interval,count,stop,json?nullptr:show_cli);if(output)write_new(*output,json_history(h,named));if(json)cout<<json_history(h,named);if(interrupted)return 130;if(h.empty())return 1;for(auto&s:h)for(auto&v:s.services)if(v.status=="missing"||v.status=="unknown"||v.status=="unavailable"||v.status=="permission_denied")return 1;return 0;
 }catch(const exception&e){cerr<<"ServicePulse: "<<e.what()<<"\n";return 2;}}
