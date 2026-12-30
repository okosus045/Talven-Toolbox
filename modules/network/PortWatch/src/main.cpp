#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>
#include <tuple>
#include <cstring>
#ifdef _WIN32
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <iphlpapi.h>
#include <commdlg.h>
#include <shellapi.h>
#else
#include <arpa/inet.h>
#include <unistd.h>
#include <fcntl.h>
#include <signal.h>
#endif
namespace fs=std::filesystem;
using Clock=std::chrono::steady_clock;
using Ports=std::set<int>;
struct Row{std::string protocol,address,scope,owner,owner_state="unknown";int port=0,family=0;uint64_t pid=0,inode=0;};
std::string clean(std::string s,size_t cap);
struct Snapshot{Ports ports;std::string protocol;std::vector<Row> rows;std::map<std::string,std::string> coverage;bool owner_partial=false;};
uint64_t integer(std::string s,int base=10){if(s.empty()||s.size()>20||s.find_first_not_of(base==16?"0123456789abcdefABCDEF":"0123456789")!=std::string::npos)throw std::runtime_error("invalid integer");size_t pos=0;auto v=std::stoull(s,&pos,base);if(pos!=s.size())throw std::runtime_error("invalid integer");return v;}
Ports ports_parse(const std::string&s){if(s.empty()||s.size()>2048)throw std::runtime_error("enter ports");Ports p;size_t start=0;while(start<s.size()){auto end=s.find(',',start);auto part=s.substr(start,end==std::string::npos?s.size()-start:end-start);auto cut=part.find('-');auto lo=integer(part.substr(0,cut));auto hi=cut==std::string::npos?lo:integer(part.substr(cut+1));if(!lo||hi>65535||hi<lo||hi-lo>=128)throw std::runtime_error("ports 1..65535, maximum 128");for(auto n=lo;n<=hi;++n){p.insert(int(n));if(p.size()>128)throw std::runtime_error("maximum 128 unique ports");}if(end==std::string::npos)break;start=end+1;if(start==s.size())throw std::runtime_error("empty port");}return p;}
bool wanted(std::string p,std::string s){return p=="both"||p==s;}
std::string scope(const unsigned char*a,int family){auto n=family==4?4:16;bool zero=std::all_of(a,a+n,[](auto x){return x==0;});if(zero)return "wildcard";if(family==4&&a[0]==127)return "loopback";if(family==6&&a[15]==1&&std::all_of(a,a+15,[](auto x){return x==0;}))return "loopback";return "specific";}
std::string addr_text(const unsigned char*a,int family){char b[INET6_ADDRSTRLEN]{};
#ifdef _WIN32
 if(!InetNtopA(family==4?AF_INET:AF_INET6,(void*)a,b,sizeof b))return {};
#else
 if(!inet_ntop(family==4?AF_INET:AF_INET6,a,b,sizeof b))return {};
#endif
 return b;}
Row proc_address(std::string local,int family){auto colon=local.find(':');if(colon==std::string::npos)throw std::runtime_error("bad local endpoint");auto h=local.substr(0,colon);int bytes=family==4?4:16;if(h.size()!=size_t(bytes*2))throw std::runtime_error("bad local address");unsigned char a[16]{};for(int chunk=0;chunk<bytes/4;++chunk)for(int j=0;j<4;++j)a[chunk*4+j]=static_cast<unsigned char>(integer(h.substr(chunk*8+(3-j)*2,2),16));auto port=integer(local.substr(colon+1),16);if(port>65535)throw std::runtime_error("bad port");Row r;r.address=addr_text(a,family);r.scope=scope(a,family);r.family=family;r.port=int(port);return r;}
std::string parse_proc(std::istream&f,const std::string&proto,int family,const Ports&p,std::vector<Row>&out,size_t&examined,std::atomic<bool>&stop){std::string line;if(!std::getline(f,line)||line.find("local_address")==std::string::npos)return "unavailable";bool partial=false;while(std::getline(f,line)){if(stop||examined>=50000||out.size()>=10000)return "partial";++examined;try{std::istringstream s(line);std::string sl,local,st,discard; // Remote field consumed as an opaque token only, never interpreted/retained.
 if(!(s>>sl>>local>>discard>>st))throw std::runtime_error("malformed");discard.clear();if(proto=="tcp"&&st!="0A")continue;auto row=proc_address(local,family);if(!p.count(row.port))continue;for(int i=0;i<5;++i){if(!(s>>discard))throw std::runtime_error("malformed");} // tx/rx, tr/time, retransmit, uid, timeout
 std::string inode;if(!(s>>inode))throw std::runtime_error("missing inode");row.inode=integer(inode);row.protocol=proto;out.push_back(row);}catch(...){partial=true;}}
 return partial?"partial":"complete";}
#ifdef _WIN32
std::string utf8(const wchar_t*s){int n=WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,s,-1,nullptr,0,nullptr,nullptr);if(n<=0)return {};std::string r(n,'\0');WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,s,-1,r.data(),n,nullptr,nullptr);r.pop_back();return r;}
std::wstring wide(const std::string&s){int n=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s.c_str(),-1,nullptr,0);if(n<=0)return {};std::wstring r(n,L'\0');MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s.c_str(),-1,r.data(),n);r.pop_back();return r;}
std::pair<std::string,std::string> process_name(uint64_t pid){if(!pid)return {"","pid_absent"};HANDLE h=OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION,FALSE,DWORD(pid));if(!h)return {"",GetLastError()==ERROR_ACCESS_DENIED?"permission_denied":"process_gone_or_unavailable"};wchar_t text[32768]{};DWORD len=32768;BOOL ok=QueryFullProcessImageNameW(h,0,text,&len);DWORD err=ok?0:GetLastError();CloseHandle(h);if(!ok)return {"",err==ERROR_ACCESS_DENIED?"permission_denied":"process_gone_or_unavailable"};std::wstring path(text,len);auto i=path.find_last_of(L"/\\");return {clean(utf8(path.substr(i==std::wstring::npos?0:i+1).c_str()),240),"owner_observed"};}
void add_win(std::vector<Row>&out,const Ports&p,const std::string&proto,int family,const unsigned char*a,DWORD rawport,DWORD pid){int port=ntohs(static_cast<unsigned short>(rawport));if(!p.count(port))return;Row r;r.protocol=proto;r.port=port;r.family=family;r.address=addr_text(a,family);r.scope=scope(a,family);r.pid=pid;out.push_back(std::move(r));}
std::string win_table(const std::string&proto,int family,const Ports&p,std::vector<Row>&out,size_t&examined,std::atomic<bool>&stop){DWORD size=0;auto get=[&](void*buf,DWORD*len){return proto=="tcp"?GetExtendedTcpTable(buf,len,FALSE,family==4?AF_INET:AF_INET6,TCP_TABLE_OWNER_PID_LISTENER,0):GetExtendedUdpTable(buf,len,FALSE,family==4?AF_INET:AF_INET6,UDP_TABLE_OWNER_PID,0);};DWORD e=get(nullptr,&size);if(e!=ERROR_INSUFFICIENT_BUFFER||size<4||size>16*1024*1024)return e==ERROR_ACCESS_DENIED?"permission_denied":"unavailable";std::vector<unsigned char> data(size);for(int tries=0;tries<3;++tries){e=get(data.data(),&size);if(e!=ERROR_INSUFFICIENT_BUFFER)break;if(size>16*1024*1024)return "partial";data.resize(size);}if(e!=NO_ERROR)return e==ERROR_ACCESS_DENIED?"permission_denied":"unavailable";
 auto each=[&](auto*t,auto fn){DWORD n=t->dwNumEntries;size_t offset=reinterpret_cast<unsigned char*>(&t->table[0])-data.data();if(offset>data.size()||n>(data.size()-offset)/sizeof(t->table[0]))return std::string("partial");for(DWORD i=0;i<n;++i){if(stop||examined>=50000||out.size()>=10000)return std::string("partial");++examined;fn(t->table[i]);}return std::string("complete");};
 if(proto=="tcp"&&family==4)return each(reinterpret_cast<MIB_TCPTABLE_OWNER_PID*>(data.data()),[&](auto&r){if(r.dwState==MIB_TCP_STATE_LISTEN)add_win(out,p,proto,4,reinterpret_cast<unsigned char*>(&r.dwLocalAddr),r.dwLocalPort,r.dwOwningPid);});
 if(proto=="tcp")return each(reinterpret_cast<MIB_TCP6TABLE_OWNER_PID*>(data.data()),[&](auto&r){if(r.dwState==MIB_TCP_STATE_LISTEN)add_win(out,p,proto,6,r.ucLocalAddr,r.dwLocalPort,r.dwOwningPid);});
 if(family==4)return each(reinterpret_cast<MIB_UDPTABLE_OWNER_PID*>(data.data()),[&](auto&r){add_win(out,p,proto,4,reinterpret_cast<unsigned char*>(&r.dwLocalAddr),r.dwLocalPort,r.dwOwningPid);});
 return each(reinterpret_cast<MIB_UDP6TABLE_OWNER_PID*>(data.data()),[&](auto&r){add_win(out,p,proto,6,r.ucLocalAddr,r.dwLocalPort,r.dwOwningPid);});}
#elif defined(__linux__)
void linux_owners(std::vector<Row>&rows,bool&partial,std::atomic<bool>&stop){std::map<uint64_t,std::vector<size_t>> wanted;for(size_t i=0;i<rows.size();++i)if(rows[i].inode)wanted[rows[i].inode].push_back(i);if(wanted.empty())return;size_t processes=0,fds=0;std::error_code ec;
 for(fs::directory_iterator it("/proc",fs::directory_options::skip_permission_denied,ec),end;it!=end&&!stop;it.increment(ec)){if(ec){partial=true;break;}auto name=it->path().filename().string();if(name.empty()||name.find_first_not_of("0123456789")!=std::string::npos)continue;if(++processes>4096){partial=true;break;}std::error_code err;auto fdpath=it->path()/"fd";for(fs::directory_iterator j(fdpath,err),je;j!=je&&!stop;j.increment(err)){if(err){partial=true;break;}if(++fds>50000){partial=true;break;}char b[128];auto n=readlink(j->path().c_str(),b,sizeof b);if(n<10||n>=int(sizeof b))continue;std::string s(b,size_t(n));if(s.compare(0,8,"socket:[")||s.back()!=']')continue;try{auto inode=integer(s.substr(8,s.size()-9));auto k=wanted.find(inode);if(k==wanted.end())continue;std::ifstream f(it->path()/"comm");std::string owner;std::getline(f,owner);owner=clean(owner,128);for(auto idx:k->second){auto&r=rows[idx];if(r.pid&&r.pid!=integer(name)){r.owner_state="multiple_owners_observed";continue;}r.pid=integer(name);r.owner=owner;r.owner_state=owner.empty()?"owner_name_unavailable":"owner_observed";}}catch(...){}}
 if(err)partial=true;if(fds>50000)break;}
 if(ec||stop)partial=true;for(auto&r:rows)if(!r.pid)r.owner_state="pid_not_observed";}
#endif
Snapshot capture(const Ports&p,const std::string&protocol,std::atomic<bool>&stop){if(protocol!="both"&&protocol!="tcp"&&protocol!="udp")throw std::runtime_error("protocol tcp, udp or both");Snapshot s{p,protocol,{},{},false};for(auto proto:{std::string("tcp"),std::string("udp")})if(wanted(protocol,proto)){size_t examined=0;for(int fam:{4,6}){std::string status="unavailable";if(!stop){
#ifdef _WIN32
 status=win_table(proto,fam,p,s.rows,examined,stop);
#elif defined(__linux__)
 std::ifstream f("/proc/net/"+proto+(fam==6?"6":""));if(f)status=parse_proc(f,proto,fam,p,s.rows,examined,stop);
#endif
 }s.coverage[proto+std::to_string(fam)]=status;}}
#ifdef _WIN32
 std::map<uint64_t,std::pair<std::string,std::string>> cache;for(auto&r:s.rows){if(stop){s.owner_partial=true;break;}auto it=cache.find(r.pid);if(it==cache.end()){if(cache.size()>=1024){s.owner_partial=true;r.owner_state="owner_limit";continue;}it=cache.emplace(r.pid,process_name(r.pid)).first;}r.owner=it->second.first;r.owner_state=it->second.second;}
#elif defined(__linux__)
 linux_owners(s.rows,s.owner_partial,stop);
#endif
 return s;}
std::string clean(std::string s,size_t cap){std::string out;for(size_t i=0;i<s.size()&&out.size()<cap;){unsigned char b=s[i];if(b<128){out+=(b<32||b==127)?'?':char(b);++i;continue;}int n=b>=0xc2&&b<=0xdf?2:b>=0xe0&&b<=0xef?3:b>=0xf0&&b<=0xf4?4:0;bool ok=n&&i+size_t(n)<=s.size();if(ok){for(int j=1;j<n;++j)if((static_cast<unsigned char>(s[i+j])&0xc0)!=0x80)ok=false;unsigned char a=s[i+1];if((b==0xe0&&a<0xa0)||(b==0xed&&a>=0xa0)||(b==0xf0&&a<0x90)||(b==0xf4&&a>=0x90))ok=false;}if(!ok){out+='?';++i;}else{if(out.size()+size_t(n)>cap)break;out+=s.substr(i,n);i+=n;}}return out;}
std::string esc(const std::string&s){std::string r="\"";for(unsigned char c:s){if(c=='"'||c=='\\'){r+='\\';r+=char(c);}else if(c<32||c==127){char b[7];std::snprintf(b,sizeof b,"\\u%04x",c);r+=b;}else r+=char(c);}return r+'"';}
std::string json(const Snapshot&s,bool redacted){std::ostringstream o;o<<"{\"schema\":2,\"redacted\":"<<(redacted?"true":"false")<<",\"owner_partial\":"<<(s.owner_partial?"true":"false")<<",\"coverage\":{";bool comma=false;for(auto&c:s.coverage){if(comma)o<<',';comma=true;o<<esc(c.first)<<':'<<esc(c.second);}o<<"},\"ports\":[";comma=false;for(int p:s.ports)for(auto proto:{std::string("tcp"),std::string("udp")})if(wanted(s.protocol,proto)){if(comma)o<<',';comma=true;bool observed=false;for(auto&r:s.rows)if(r.port==p&&r.protocol==proto){observed=true;break;}bool complete=s.coverage.at(proto+"4")=="complete"&&s.coverage.at(proto+"6")=="complete";o<<"{\"port\":"<<p<<",\"protocol\":"<<esc(proto)<<",\"state\":"<<esc(observed?"observed":complete?"not_observed":"unavailable_or_partial")<<'}';}
 o<<"],\"observations\":[";comma=false;for(auto&r:s.rows){if(comma)o<<',';comma=true;o<<"{\"protocol\":"<<esc(r.protocol)<<",\"port\":"<<r.port<<",\"family\":"<<r.family<<",\"scope\":"<<esc(r.scope)<<",\"owner_state\":"<<esc(r.owner_state);if(!redacted)o<<",\"local_address\":"<<esc(r.address)<<",\"pid\":"<<(r.pid?std::to_string(r.pid):"null")<<",\"owner\":"<<esc(r.owner);o<<'}';}o<<"],\"note\":\"OS observations only: not proof of port availability, reachability or external exposure.\"}";return o.str();}
std::string plain(const Snapshot&s,bool redact){std::ostringstream o;o<<"Local snapshot only; not proof of availability or exposure.\n";for(auto&c:s.coverage)o<<c.first<<": "<<c.second<<"  ";o<<"\n";for(int p:s.ports)for(auto proto:{std::string("tcp"),std::string("udp")})if(wanted(s.protocol,proto)){bool seen=false;for(auto&r:s.rows)if(r.port==p&&r.protocol==proto){seen=true;o<<proto<<' '<<p<<" IPv"<<r.family<<' '<<r.scope;if(!redact)o<<' '<<r.address<<' '<<(r.pid?std::to_string(r.pid):"?")<<' '<<r.owner;o<<" ["<<r.owner_state<<"]\n";}if(!seen)o<<proto<<' '<<p<<": "<<(s.coverage.at(proto+"4")=="complete"&&s.coverage.at(proto+"6")=="complete"?"not observed":"unavailable/partial")<<'\n';}return o.str();}
bool export_new(const fs::path&p,const std::string&s){
#ifdef _WIN32
 HANDLE h=CreateFileW(p.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);if(h==INVALID_HANDLE_VALUE)return false;DWORD n=0;BOOL ok=WriteFile(h,s.data(),DWORD(s.size()),&n,nullptr);CloseHandle(h);return ok&&n==s.size();
#else
 int fd=open(p.c_str(),O_WRONLY|O_CREAT|O_EXCL,0600);if(fd<0)return false;size_t n=0;while(n<s.size()){auto w=write(fd,s.data()+n,s.size()-n);if(w<=0){close(fd);return false;}n+=size_t(w);}return close(fd)==0;
#endif
}
#ifdef _WIN32
HWND gports,gproto,gout,ginspect,gwatch,gstop,gsave,gredact;std::atomic<bool>gcancel{false};std::thread gworker;Snapshot gcurrent;bool gactive=false,ghave=false;
std::wstring getText(HWND h){int n=GetWindowTextLengthW(h);std::wstring s(n+1,L'\0');GetWindowTextW(h,s.data(),n+1);s.resize(n);return s;}
void show(std::string s){std::string t;for(char c:s){if(c=='\n')t+='\r';t+=c;}auto w=wide(t);SetWindowTextW(gout,w.c_str());}
bool redact(){return SendMessageW(gredact,BM_GETCHECK,0,0)==BST_CHECKED;}
void active(bool on){gactive=on;for(HWND h:{gports,gproto,ginspect,gwatch})EnableWindow(h,!on);EnableWindow(gstop,on);EnableWindow(gsave,!on&&ghave);}
void start(HWND w,bool watch){if(gactive)return;try{auto p=ports_parse(utf8(getText(gports).c_str()));auto choice=SendMessageW(gproto,CB_GETCURSEL,0,0);std::string proto=choice==1?"tcp":choice==2?"udp":"both";gcancel=false;ghave=false;active(true);show("Reading selected local port metadata...");gworker=std::thread([w,p,proto,watch]{try{auto end=Clock::now()+std::chrono::seconds(60);do{auto s=capture(p,proto,gcancel);if(!gcancel){auto*ptr=new Snapshot(std::move(s));if(!PostMessageW(w,WM_APP+1,0,(LPARAM)ptr))delete ptr;}if(!watch)break;auto next=Clock::now()+std::chrono::seconds(2);while(!gcancel&&Clock::now()<next&&Clock::now()<end)std::this_thread::sleep_for(std::chrono::milliseconds(25));}while(!gcancel&&Clock::now()<end);PostMessageW(w,WM_APP+2,0,0);}catch(...){PostMessageW(w,WM_APP+2,1,0);}});}catch(...){MessageBoxW(w,L"Enter 1-128 local ports (1..65535), comma-separated or ranges.",L"PortWatch",MB_OK|MB_ICONERROR);}}
void save(HWND w){wchar_t path[32768]{};OPENFILENAMEW f{};f.lStructSize=sizeof f;f.hwndOwner=w;f.lpstrFilter=L"JSON report\0*.json\0\0";f.lpstrFile=path;f.nMaxFile=32768;f.lpstrDefExt=L"json";f.Flags=OFN_OVERWRITEPROMPT|OFN_NOCHANGEDIR;if(GetSaveFileNameW(&f)&&!export_new(path,json(gcurrent,redact())))MessageBoxW(w,L"Cannot create new file; existing files not overwritten.",L"PortWatch",MB_OK|MB_ICONERROR);}
LRESULT CALLBACK wnd(HWND w,UINT m,WPARAM wp,LPARAM lp){switch(m){case WM_CREATE:{auto mk=[&](const wchar_t*c,const wchar_t*t,DWORD st,int x,int y,int width,int h,int id=0){auto hnd=CreateWindowExW(0,c,t,WS_CHILD|WS_VISIBLE|st,x,y,width,h,w,(HMENU)(INT_PTR)id,GetModuleHandleW(nullptr),nullptr);SendMessageW(hnd,WM_SETFONT,(WPARAM)GetStockObject(DEFAULT_GUI_FONT),TRUE);return hnd;};mk(L"STATIC",L"PORTWATCH 0.2 | Read-only local socket observations",0,16,12,700,25);mk(L"STATIC",L"Ports",0,16,47,45,24);gports=mk(L"EDIT",L"80,443,8080",WS_BORDER,65,44,295,26,10);gproto=mk(L"COMBOBOX",L"",CBS_DROPDOWNLIST,375,44,130,120,11);for(auto s:{L"Both",L"TCP",L"UDP"})SendMessageW(gproto,CB_ADDSTRING,0,(LPARAM)s);SendMessageW(gproto,CB_SETCURSEL,0,0);gredact=mk(L"BUTTON",L"Redact details",BS_AUTOCHECKBOX,520,45,150,26,12);SendMessageW(gredact,BM_SETCHECK,BST_CHECKED,0);ginspect=mk(L"BUTTON",L"Inspect now",0,16,82,125,28,13);gwatch=mk(L"BUTTON",L"Watch / 2s (60s)",0,150,82,155,28,14);gstop=mk(L"BUTTON",L"Stop",0,315,82,90,28,15);gsave=mk(L"BUTTON",L"Save JSON",0,415,82,110,28,16);gout=mk(L"EDIT",L"No automatic inspection. Select ports and click Inspect or Watch.",WS_BORDER|ES_MULTILINE|ES_READONLY|WS_VSCROLL|WS_HSCROLL,16,124,730,420,17);active(false);return 0;}
 case WM_SIZE:if(gout)MoveWindow(gout,16,124,std::max(100,int(LOWORD(lp))-32),std::max(100,int(HIWORD(lp))-140),TRUE);return 0;
 case WM_COMMAND:switch(LOWORD(wp)){case 12:if(ghave)show(plain(gcurrent,redact()));break;case 13:start(w,false);break;case 14:start(w,true);break;case 15:gcancel=true;break;case 16:if(ghave&&!gactive)save(w);break;}return 0;
 case WM_APP+1:{auto*p=reinterpret_cast<Snapshot*>(lp);gcurrent=std::move(*p);delete p;ghave=true;show(plain(gcurrent,redact()));return 0;}
 case WM_APP+2:if(gworker.joinable())gworker.join();active(false);if(wp)show("Query failed.");else if(!ghave)show("Stopped before a completed snapshot.");return 0;
 case WM_CLOSE:gcancel=true;if(gworker.joinable())gworker.join();{MSG q;while(PeekMessageW(&q,w,WM_APP+1,WM_APP+1,PM_REMOVE))delete reinterpret_cast<Snapshot*>(q.lParam);}DestroyWindow(w);return 0;case WM_DESTROY:PostQuitMessage(0);return 0;}return DefWindowProcW(w,m,wp,lp);}
int gui(){WNDCLASSW c{};c.lpfnWndProc=wnd;c.hInstance=GetModuleHandleW(nullptr);c.lpszClassName=L"PortWatchNative";c.hCursor=LoadCursorW(nullptr,IDC_ARROW);c.hbrBackground=(HBRUSH)(COLOR_WINDOW+1);if(!RegisterClassW(&c))return 2;HWND w=CreateWindowW(c.lpszClassName,L"PortWatch 0.2",WS_OVERLAPPEDWINDOW,CW_USEDEFAULT,CW_USEDEFAULT,810,620,nullptr,nullptr,c.hInstance,nullptr);if(!w)return 2;ShowWindow(w,SW_SHOW);MSG msg;while(GetMessageW(&msg,nullptr,0,0)>0){TranslateMessage(&msg);DispatchMessageW(&msg);}return 0;}
#else
int gui(){std::cerr<<"Native GUI currently Windows only; use CLI.\n";return 2;}
#endif
std::atomic<bool> cli_stop{false};
#ifdef _WIN32
BOOL WINAPI signal_stop_win(DWORD type){if(type==CTRL_C_EVENT||type==CTRL_BREAK_EVENT){cli_stop.store(true);return TRUE;}return FALSE;}
#else
void signal_stop(int){cli_stop.store(true);}
#endif
void check(bool v,const char*m){if(!v)throw std::runtime_error(m);}
void selftest(){check(ports_parse("80,81-83,80")==Ports{80,81,82,83},"port ranges");for(auto s:{"0","65536","1-130","3-1","80,","a","80,,81"}){bool bad=false;try{ports_parse(s);}catch(...){bad=true;}check(bad,"invalid selection");}auto v4=proc_address("0100007F:1F90",4);check(v4.port==8080&&v4.address=="127.0.0.1"&&v4.scope=="loopback","IPv4 local");auto v6=proc_address("00000000000000000000000001000000:0050",6);check(v6.address=="::1"&&v6.port==80&&v6.scope=="loopback","IPv6 local");
 std::istringstream f("sl local_address rem_address st tx_queue rx_queue tr tm->when retrnsmt uid timeout inode\n0: 00000000:0050 opaque 0A 0:0 00:0 0 0 0 123\n1: 0100007F:0050 opaque 01 0:0 00:0 0 0 0 456\n2: 00000000:0016 opaque 0A 0:0 00:0 0 0 0 789\n");std::vector<Row>rows;size_t examined=0;std::atomic<bool>stop{false};check(parse_proc(f,"tcp",4,{80},rows,examined,stop)=="complete"&&rows.size()==1&&rows[0].inode==123,"listener scope");
 rows[0].owner="private-process";rows[0].pid=9876;Snapshot s{{80},"tcp",rows,{{"tcp4","complete"},{"tcp6","unavailable"}},false};auto j=json(s,true);check(j.find("private-process")==std::string::npos&&j.find("9876")==std::string::npos&&j.find("0.0.0.0")==std::string::npos,"redacted");check(json(s,false).find("private-process")!=std::string::npos,"local detail");check(j.find("\"state\":\"observed\"")!=std::string::npos,"observed despite partial");s.rows.clear();check(json(s,true).find("unavailable_or_partial")!=std::string::npos,"partial absence");stop=true;std::istringstream g("local_address\n0: 00000000:0050 opaque 0A 0:0 00:0 0 0 0 123\n");check(parse_proc(g,"tcp",4,{80},rows,examined,stop)=="partial","cancel");std::cout<<"Self-test passed (16 assertions)\n";}
int run(std::vector<std::string>a){try{if(a.empty()){
#ifdef _WIN32
 return gui();
#else
 a.push_back("--help");
#endif
 }if(a[0]=="--help"){std::cout<<"portwatch gui | inspect --ports LIST [--protocol tcp|udp|both --redacted --output FILE] | watch --ports LIST [--seconds 1..3600 --interval 1..60] | --self-test\n";return 0;}if(a[0]=="gui"||a[0]=="--gui")return gui();if(a[0]=="--self-test"){selftest();return 0;}if(a[0]!="inspect"&&a[0]!="watch")throw std::runtime_error("unknown command");std::string proto="both",path;Ports p;bool red=false;int secs=10,interval=2;for(size_t i=1;i<a.size();++i){if(a[i]=="--redacted")red=true;else if(i+1<a.size()&&a[i]=="--ports")p=ports_parse(a[++i]);else if(i+1<a.size()&&a[i]=="--protocol")proto=a[++i];else if(i+1<a.size()&&a[i]=="--output")path=a[++i];else if(i+1<a.size()&&a[i]=="--seconds"){auto v=integer(a[++i]);if(v<1||v>3600)throw std::runtime_error("duration 1..3600");secs=int(v);}else if(i+1<a.size()&&a[i]=="--interval"){auto v=integer(a[++i]);if(v<1||v>60)throw std::runtime_error("interval 1..60");interval=int(v);}else throw std::runtime_error("invalid option");}if(p.empty())throw std::runtime_error("select ports explicitly");
#ifdef _WIN32
 SetConsoleCtrlHandler(signal_stop_win,TRUE);
#else
 signal(SIGINT,signal_stop);
#endif
 Snapshot s;bool have=false;auto end=Clock::now()+std::chrono::seconds(secs);do{auto next=capture(p,proto,cli_stop);if(!cli_stop){s=std::move(next);have=true;std::cout<<plain(s,red)<<std::flush;}if(a[0]=="inspect")break;auto wait=Clock::now()+std::chrono::seconds(interval);while(!cli_stop&&Clock::now()<end&&Clock::now()<wait)std::this_thread::sleep_for(std::chrono::milliseconds(25));}while(!cli_stop&&Clock::now()<end);if(have&&!path.empty()&&!export_new(fs::u8path(path),json(s,red)))throw std::runtime_error("cannot create new output");if(cli_stop)return 130;return have&&std::any_of(s.coverage.begin(),s.coverage.end(),[](auto&x){return x.second=="complete";})?0:1;}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 2;}}
int entry(int argc,char**argv){std::vector<std::string>a;
#ifdef _WIN32
 WSADATA ws{};if(WSAStartup(MAKEWORD(2,2),&ws)!=0)return 2;int n=0;auto v=CommandLineToArgvW(GetCommandLineW(),&n);if(!v)return 2;for(int i=1;i<n;++i)a.push_back(utf8(v[i]));LocalFree(v);
#else
 for(int i=1;i<argc;++i)a.emplace_back(argv[i]);
#endif
 return run(a);}
#if defined(_WIN32) && defined(DESKTOP_ENTRY)
int WINAPI WinMain(HINSTANCE,HINSTANCE,LPSTR,int){return entry(0,nullptr);}
#else
int main(int argc,char**argv){return entry(argc,argv);}
#endif
