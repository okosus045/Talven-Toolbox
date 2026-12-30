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
#include <cerrno>
#ifdef _WIN32
#include <windows.h>
#include <tlhelp32.h>
#include <psapi.h>
#include <commdlg.h>
#else
#include <fcntl.h>
#include <unistd.h>
#endif
using namespace std;
namespace fs=std::filesystem;
using Clock=chrono::steady_clock;
using U=uint64_t;
struct Sample { U pid; optional<U> ppid,birth,rss; string name; optional<double> cpu; double observed; };
struct Row { Sample s; optional<double> cpu; optional<U> parent; string relation,sampling; };
struct Map { map<U,Row> rows; map<U,vector<U>> children; vector<U> roots; bool complete; size_t first,final; double interval; };
static double now(){return chrono::duration<double>(Clock::now().time_since_epoch()).count();}
string lname(string s){for(auto &c:s) if(c>='A'&&c<='Z')c=char(c+32);return s;}
string safe(string s){auto p=s.find_last_of("/\\"); if(p!=string::npos)s=s.substr(p+1);for(auto&c:s)if((unsigned char)c<32||c==127)c='?';return s;}
pair<optional<double>,string> delta(const Sample* a,const Sample& b){
 if(!a)return {{},"new-process"};
 if(!a->birth||!b.birth)return {{},"identity-unknown"};
 if(a->birth!=b.birth)return {{},"pid-reused"};
 if(!a->cpu||!b.cpu)return {{},"cpu-unknown"};
 double d=*b.cpu-*a->cpu,t=b.observed-a->observed;
 if(t<=0||d<0||!isfinite(d/t*100))return {{},"counter-invalid"};
 return {d/t*100,"sampled"};
}
Map build(const vector<Sample>& a,const vector<Sample>& b,bool complete=true,double interval=.5){
 Map m{{},{},{},complete,a.size(),b.size(),interval};map<U,const Sample*> aa,bb;
 for(auto&x:a)aa[x.pid]=&x;
 for(auto&x:b)bb[x.pid]=&x;
 for(auto&[pid,s]:bb){
  auto t=delta(aa.count(pid)?aa.at(pid):nullptr,*s);
  Row r{*s,t.first,{},"root",t.second};r.s.name=safe(r.s.name);
  if(!s->ppid)r.relation="parent-unknown";else if(*s->ppid==0)r.relation="root";else if(*s->ppid==pid)r.relation="cycle";
  else if(!bb.count(*s->ppid))r.relation="parent-not-observed";else {auto p=bb.at(*s->ppid);
    if(s->birth&&p->birth&&*p->birth>*s->birth)r.relation="parent-newer-than-child";
    else {r.parent=s->ppid;r.relation=s->birth&&p->birth?"linked":"linked-identity-uncertain";}
  }
  m.rows.emplace(pid,move(r));
 }
 set<U> done;
 for(auto&[pid,row]:m.rows){vector<U> route;map<U,size_t> pos;optional<U> cur=pid;
  while(cur&&!done.count(*cur)&&!pos.count(*cur)){pos[*cur]=route.size();route.push_back(*cur);cur=m.rows.at(*cur).parent;}
  if(cur&&pos.count(*cur))for(size_t i=pos[*cur];i<route.size();i++){auto&r=m.rows.at(route[i]);r.parent.reset();r.relation="cycle";}
  done.insert(route.begin(),route.end());
 }
 for(auto&[pid,row]:m.rows){if(row.parent)m.children[*row.parent].push_back(pid);else m.roots.push_back(pid);}
 auto cmp=[&](U x,U y){return make_pair(lname(m.rows.at(x).s.name),x)<make_pair(lname(m.rows.at(y).s.name),y);};
 sort(m.roots.begin(),m.roots.end(),cmp);for(auto&[p,v]:m.children)sort(v.begin(),v.end(),cmp);
 return m;
}
#ifdef _WIN32
string utf8(const wchar_t* s){int n=WideCharToMultiByte(CP_UTF8,0,s,-1,nullptr,0,nullptr,nullptr);if(n<=0)return {};vector<char>b(n);WideCharToMultiByte(CP_UTF8,0,s,-1,b.data(),n,nullptr,nullptr);return string(b.data());}
wstring wide(const string&s){int n=MultiByteToWideChar(CP_UTF8,0,s.data(),(int)s.size(),nullptr,0);if(n<=0)return {};wstring b(n,L'\0');MultiByteToWideChar(CP_UTF8,0,s.data(),(int)s.size(),b.data(),n);return b;}
U ft(FILETIME f){return (U(f.dwHighDateTime)<<32)|f.dwLowDateTime;}
pair<vector<Sample>,bool> snapshot(bool full,atomic<bool>&stop){
 vector<Sample> v;bool complete=true;double end=now()+8;
 FILETIME captured{};GetSystemTimeAsFileTime(&captured);HANDLE h=CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS,0);if(h==INVALID_HANDLE_VALUE)throw runtime_error("Toolhelp snapshot unavailable");
 PROCESSENTRY32W e{};e.dwSize=sizeof(e);BOOL ok=Process32FirstW(h,&e);
 if(!ok){CloseHandle(h);throw runtime_error("Process enumeration unavailable");}
 while(ok){if(stop||now()>=end||v.size()>=10000){complete=false;break;}Sample s{};s.pid=e.th32ProcessID;if(full){s.ppid=e.th32ParentProcessID;s.name=utf8(e.szExeFile);}
 HANDLE p=OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION,FALSE,e.th32ProcessID);
 if(p){FILETIME c,x,k,u;if(GetProcessTimes(p,&c,&x,&k,&u)){s.birth=ft(c);s.cpu=double(ft(k)+ft(u))/1e7;if(*s.birth>ft(captured)){s.name.clear();s.ppid.reset();}}
 if(full){PROCESS_MEMORY_COUNTERS pm{};pm.cb=sizeof(pm);if(GetProcessMemoryInfo(p,&pm,sizeof(pm)))s.rss=pm.WorkingSetSize;}
 CloseHandle(p);}
 s.observed=now();v.push_back(move(s));ok=Process32NextW(h,&e);}
 CloseHandle(h);return {v,complete};
}
#else
optional<Sample> parse_stat(U pid,const string&s,bool full,double ticks,double pages,double observed){
 auto l=s.find('('),r=s.rfind(')');if(l==string::npos||r==string::npos||r<=l||r+2>=s.size())return {};
 istringstream in(s.substr(r+2));vector<string> f;string z;while(in>>z)f.push_back(z);if(f.size()<22)return {};
 try{Sample q{};q.pid=pid;q.observed=observed;q.birth=stoull(f[19]);q.cpu=((double)stoull(f[11])+(double)stoull(f[12]))/ticks;
 if(full){q.ppid=stoull(f[1]);q.name=s.substr(l+1,r-l-1);auto rs=stoll(f[21]);if(rs>=0)q.rss=U(rs)*U(pages);}return q;}catch(...){return {};}
}
pair<vector<Sample>,bool> snapshot(bool full,atomic<bool>&stop){
 vector<Sample> v;bool complete=true;double end=now()+8;long ticks=sysconf(_SC_CLK_TCK),pages=sysconf(_SC_PAGESIZE);if(ticks<=0||pages<=0)throw runtime_error("Clock/page size unavailable");
 vector<U> ids;error_code ec;for(fs::directory_iterator i("/proc",ec),e;!ec&&i!=e;i.increment(ec)){
  string name=i->path().filename().string();if(!name.empty()&&all_of(name.begin(),name.end(),[](char c){return c>='0'&&c<='9';})){try{ids.push_back(stoull(name));}catch(...){}}
 } if(ec)throw runtime_error("/proc enumeration unavailable");sort(ids.begin(),ids.end());
 for(U pid:ids){if(stop||now()>=end||v.size()>=10000){complete=false;break;}
  ifstream f("/proc/"+to_string(pid)+"/stat",ios::binary);char buf[4096];f.read(buf,sizeof buf);auto n=f.gcount();if(!n||n==sizeof buf)continue;
  auto s=parse_stat(pid,string(buf,(size_t)n),full,ticks,pages,now());if(s)v.push_back(move(*s));else v.push_back(Sample{pid,{},{},{},{},{},now()});
 }return {v,complete};
}
#endif
Map sample(double interval,atomic<bool>&stop){
 if(!isfinite(interval)||interval<.1||interval>3)throw runtime_error("Interval must be 0.1–3 seconds");
 auto a=snapshot(false,stop);auto end=Clock::now()+chrono::duration<double>(interval);while(!stop&&Clock::now()<end)this_thread::sleep_for(chrono::milliseconds(15));
 if(stop)throw runtime_error("Cancelled");
 auto b=snapshot(true,stop);if(stop)throw runtime_error("Cancelled");return build(a.first,b.first,a.second&&b.second,interval);
}
template<class T> string stats(vector<T> a){if(a.empty())return "{\"median\":null,\"max\":null}";sort(a.begin(),a.end());double mid=a.size()%2?(double)a[a.size()/2]:((double)a[a.size()/2-1]+a[a.size()/2])/2;ostringstream s;s<<setprecision(15)<<"{\"median\":"<<mid<<",\"max\":"<<a.back()<<"}";return s.str();}
string counts(const map<string,int>&a){ostringstream s;s<<"{";bool first=true;for(auto&[k,v]:a){if(!first)s<<",";first=false;s<<"\""<<k<<"\":"<<v;}s<<"}";return s.str();}
string aggregate(const Map&m){vector<U>rss;vector<double>cpu;map<string,int>rel,states;size_t names=0;for(auto&[pid,r]:m.rows){if(!r.s.name.empty())names++;if(r.s.rss)rss.push_back(*r.s.rss);if(r.cpu)cpu.push_back(*r.cpu);rel[r.relation]++;states[r.sampling]++;}
 ostringstream s;s<<"{\"schema\":1,\"complete\":"<<(m.complete?"true":"false")<<",\"first_sample_count\":"<<m.first<<",\"final_sample_count\":"<<m.final<<",\"observed_processes\":"<<m.rows.size()<<",\"sample_target_seconds\":"<<m.interval<<",\"name_available\":"<<names<<",\"rss_available\":"<<rss.size()<<",\"cpu_available\":"<<cpu.size()<<",\"relations\":"<<counts(rel)<<",\"sampling_states\":"<<counts(states)<<",\"individual_rss_bytes\":"<<stats(rss)<<",\"individual_cpu_percent\":"<<stats(cpu)<<",\"warning\":\"Aggregate only. RSS is not summed; CPU percent per one logical CPU.\"}\n";return s.str();
}
string tree(const Map&m,string query=""){query=lname(query);set<U>visible;for(auto&[pid,r]:m.rows)if(query.empty()||lname(r.s.name).find(query)!=string::npos||query==to_string(pid)){optional<U> p=pid;while(p&&visible.insert(*p).second)p=m.rows.at(*p).parent;}
 ostringstream out;out<<"ProcessMap | "<<m.rows.size()<<" observed | "<<(m.complete?"complete":"PARTIAL")<<"\nCPU is percent of one logical CPU; RSS individual, not summed.\n";
 vector<pair<U,int>> stack;for(auto i=m.roots.rbegin();i!=m.roots.rend();++i)stack.emplace_back(*i,0);
 while(!stack.empty()){auto [pid,d]=stack.back();stack.pop_back();if(!visible.count(pid))continue;auto&r=m.rows.at(pid);out<<string(2*min(d,30),' ')<<pid<<" "<<(r.s.name.empty()?"[unknown]":r.s.name)<<" | RSS ";if(r.s.rss)out<<fixed<<setprecision(1)<<double(*r.s.rss)/(1024*1024)<<" MiB";else out<<"unknown";out<<" | CPU ";if(r.cpu)out<<fixed<<setprecision(1)<<*r.cpu<<"%";else out<<"unknown";out<<" | "<<r.relation<<" / "<<r.sampling<<"\n";auto i=m.children.find(pid);if(i!=m.children.end())for(auto j=i->second.rbegin();j!=i->second.rend();++j)stack.emplace_back(*j,d+1);}
 return out.str();
}
void write_new(const fs::path&p,const string&s){
#ifdef _WIN32
 HANDLE h=CreateFileW(p.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);if(h==INVALID_HANDLE_VALUE)throw runtime_error("Cannot create new output");DWORD n=0;BOOL ok=WriteFile(h,s.data(),DWORD(s.size()),&n,nullptr);CloseHandle(h);if(!ok||n!=s.size())throw runtime_error("Incomplete output; partial new file may remain");
#else
 int fd=open(p.c_str(),O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0600);if(fd<0)throw runtime_error("Cannot create new output");size_t n=0;while(n<s.size()){ssize_t z=write(fd,s.data()+n,s.size()-n);if(z<=0){close(fd);throw runtime_error("Incomplete output; partial new file may remain");}n+=size_t(z);}close(fd);
#endif
}
void require(bool b){if(!b)throw runtime_error("Synthetic check failed");}
void test(){Sample a{1,0,10,1024,"x",1.,1.},b=a;b.cpu=2.;b.observed=2.;
 require(delta(&a,b).first==100.);b.birth=11;require(delta(&a,b).second=="pid-reused");b.birth=a.birth;
 Sample c{2,1,11,2048,"child",3.,2.};auto m=build({a},{b,c});require(m.rows.at(2).parent==1);require(tree(m,"child").find("1 x")!=string::npos);require(aggregate(m).find("child")==string::npos);
 b.ppid=2;b.birth.reset();c.birth.reset();m=build({},{b,c});require(m.roots.size()==2);require(m.rows.at(1).relation=="cycle");
 b.birth=20;c.birth=10;c.ppid=1;b.ppid=0;m=build({},{b,c});require(m.rows.at(2).relation=="parent-newer-than-child");require(safe("C:\\private\\app.exe")=="app.exe");
#ifndef _WIN32
 auto q=parse_stat(42,"42 (test ) name) S 1 0 0 0 0 0 0 0 0 0 100 50 0 0 0 0 0 0 1000 0 2",true,100,4096,1);require(q&&q->rss==8192&&q->cpu==1.5&&q->birth==1000);
#endif
 cout<<"Synthetic process graph, CPU identity, privacy and stat tests passed\n";
}
#ifdef _WIN32
namespace gui {
 HWND mainw,output,searchbox,intervalbox,refresh,cancel,savebtn,status;thread worker;atomic<bool> stop{false},done{false};optional<Map> current,next;string failure;
 string input(HWND h){int n=GetWindowTextLengthW(h);vector<wchar_t>b(n+1);GetWindowTextW(h,b.data(),n+1);return utf8(b.data());}
 void show(){if(current){string s=tree(*current,input(searchbox));string cr;for(char c:s){if(c=='\n')cr+='\r';cr+=c;}SetWindowTextW(output,wide(cr).c_str());EnableWindow(savebtn,TRUE);}}
 void begin(){if(worker.joinable())return;double v;try{string s=input(intervalbox);size_t n;v=stod(s,&n);if(n!=s.size())throw runtime_error("invalid");}catch(...){SetWindowTextW(status,L"Invalid interval");return;}stop=false;done=false;failure.clear();next.reset();EnableWindow(refresh,FALSE);EnableWindow(cancel,TRUE);EnableWindow(savebtn,FALSE);SetWindowTextW(status,L"Sampling ...");
 worker=thread([v]{try{next=sample(v,stop);}catch(const exception&e){failure=e.what();}done=true;});}
 void finish(){if(!done||!worker.joinable())return;worker.join();done=false;EnableWindow(refresh,TRUE);EnableWindow(cancel,FALSE);if(next){current=move(next);SetWindowTextW(status,L"Snapshot ready / local only");show();}else{SetWindowTextW(status,wide(failure).c_str());EnableWindow(savebtn,current.has_value());}}
 HWND control(const wchar_t* cls,const wchar_t* label,DWORD style,int id){HWND h=CreateWindowExW(0,cls,label,WS_CHILD|WS_VISIBLE|style,0,0,0,0,mainw,(HMENU)(INT_PTR)id,GetModuleHandleW(nullptr),nullptr);SendMessageW(h,WM_SETFONT,(WPARAM)GetStockObject(DEFAULT_GUI_FONT),TRUE);return h;}
 LRESULT CALLBACK proc(HWND h,UINT msg,WPARAM wp,LPARAM lp){switch(msg){case WM_CREATE:mainw=h;refresh=control(L"BUTTON",L"Sample",BS_PUSHBUTTON,1);cancel=control(L"BUTTON",L"Cancel",BS_PUSHBUTTON,2);savebtn=control(L"BUTTON",L"Export aggregate",BS_PUSHBUTTON,3);intervalbox=control(L"EDIT",L"0.5",WS_BORDER|ES_AUTOHSCROLL,4);searchbox=control(L"EDIT",L"",WS_BORDER|ES_AUTOHSCROLL,5);status=control(L"STATIC",L"Ready / interval sec / search PID or name",SS_LEFT,6);output=control(L"EDIT",L"",WS_BORDER|WS_VSCROLL|ES_MULTILINE|ES_AUTOVSCROLL|ES_READONLY|ES_NOHIDESEL,7);SendMessageW(output,EM_SETLIMITTEXT,5000000,0);EnableWindow(cancel,FALSE);EnableWindow(savebtn,FALSE);SetTimer(h,1,80,nullptr);return 0;
 case WM_SIZE:{int w=LOWORD(lp),height=HIWORD(lp);MoveWindow(refresh,12,12,85,28,TRUE);MoveWindow(cancel,104,12,78,28,TRUE);MoveWindow(savebtn,190,12,138,28,TRUE);MoveWindow(intervalbox,336,12,65,28,TRUE);MoveWindow(searchbox,410,12,max(80,w-422),28,TRUE);MoveWindow(status,12,48,max(60,w-24),25,TRUE);MoveWindow(output,12,77,max(60,w-24),max(60,height-89),TRUE);return 0;}
 case WM_COMMAND:if(LOWORD(wp)==1)begin();else if(LOWORD(wp)==2)stop=true;else if(LOWORD(wp)==5&&HIWORD(wp)==EN_CHANGE)show();else if(LOWORD(wp)==3&&current){wchar_t filename[32768]{};OPENFILENAMEW ofn{};ofn.lStructSize=sizeof(ofn);ofn.hwndOwner=h;ofn.lpstrFilter=L"JSON Files\0*.json\0\0";ofn.lpstrFile=filename;ofn.nMaxFile=32768;ofn.lpstrDefExt=L"json";ofn.Flags=OFN_PATHMUSTEXIST|OFN_NOCHANGEDIR;if(GetSaveFileNameW(&ofn))try{write_new(fs::path(filename),aggregate(*current));SetWindowTextW(status,L"New aggregate exported");}catch(const exception&e){MessageBoxW(h,wide(e.what()).c_str(),L"Export",MB_OK|MB_ICONERROR);}}return 0;
 case WM_TIMER:finish();return 0;case WM_DESTROY:stop=true;if(worker.joinable())worker.join();PostQuitMessage(0);return 0;}return DefWindowProcW(h,msg,wp,lp);}
 int launch(){WNDCLASSW c{};c.lpfnWndProc=proc;c.hInstance=GetModuleHandleW(nullptr);c.lpszClassName=L"ProcessMapNative";c.hCursor=LoadCursor(nullptr,IDC_ARROW);c.hbrBackground=(HBRUSH)(COLOR_WINDOW+1);RegisterClassW(&c);HWND h=CreateWindowW(c.lpszClassName,L"ProcessMap — Native process tree (read only)",WS_OVERLAPPEDWINDOW|WS_VISIBLE,CW_USEDEFAULT,CW_USEDEFAULT,960,680,nullptr,nullptr,c.hInstance,nullptr);if(!h)return 1;MSG m;while(GetMessageW(&m,nullptr,0,0)>0){TranslateMessage(&m);DispatchMessageW(&m);}return 0;}
}
#endif
int main(int argc,char**argv){try{double interval=.5;string search;bool json=false;optional<fs::path> output;
 for(int i=1;i<argc;i++){string a=argv[i];auto val=[&](){if(i+1==argc)throw runtime_error("Option value missing");return string(argv[++i]);};if(a=="--version"){cout<<"ProcessMap native 0.2.0\n";return 0;}else if(a=="--self-test"){test();return 0;}else if(a=="--help"){cout<<"ProcessMap [--interval 0.1..3] [--search name|PID] [--json] [--output new.json] [--gui]\n";return 0;}else if(a=="--interval"){string s=val();size_t n;interval=stod(s,&n);if(n!=s.size())throw runtime_error("Invalid interval");}else if(a=="--search")search=val();else if(a=="--json")json=true;else if(a=="--output")output=fs::u8path(val());else if(a=="--gui"){
#ifdef _WIN32
 return gui::launch();
#else
 throw runtime_error("Native GUI is Windows-only");
#endif
 }else throw runtime_error("Unknown option: "+a);}
 atomic<bool> stop{false};auto m=sample(interval,stop);if(output)write_new(*output,aggregate(m));cout<<(json?aggregate(m):tree(m,search));return m.complete?0:2;
 }catch(const exception&e){cerr<<"ProcessMap: "<<e.what()<<"\n";return 1;}}
