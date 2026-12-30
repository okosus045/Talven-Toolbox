#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <optional>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>
#include <cstdio>
#include <cstring>
#ifdef _WIN32
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <iphlpapi.h>
#include <netioapi.h>
#include <commdlg.h>
#include <shellapi.h>
#endif
namespace fs=std::filesystem;
using U=std::uint64_t;
using Opt=std::optional<U>;
using Clock=std::chrono::steady_clock;
struct Counter {std::string status="unavailable"; U rx=0,tx=0;std::string identity;int bits=0;};
struct Sample {double seconds;Counter c;};
struct Interval {std::string status;double duration=0;Opt rx,tx,rxwrap,txwrap;std::string rxevent,txevent;};
constexpr U UM=std::numeric_limits<U>::max();
std::string escape(const std::string&s){std::string r="\"";for(unsigned char c:s){if(c=='"'||c=='\\'){r+='\\';r+=char(c);}else if(c<32){char b[7];std::snprintf(b,sizeof b,"\\u%04x",c);r+=b;}else r+=char(c);}return r+'"';}
U uintv(const std::string&s){if(s.empty()||s.size()>20||s.find_first_not_of("0123456789")!=std::string::npos)throw std::runtime_error("invalid nonnegative byte counter");size_t used=0;auto v=std::stoull(s,&used);if(used!=s.size())throw std::runtime_error("invalid integer");return v;}
double realv(const std::string&s){size_t used=0;double v=std::stod(s,&used);if(used!=s.size()||!std::isfinite(v))throw std::runtime_error("invalid finite number");return v;}
bool valid(const Counter &c){return c.status=="ok"&&(c.bits==0||c.bits==64||(c.bits==32&&c.rx<=UINT32_MAX&&c.tx<=UINT32_MAX));}
std::pair<std::string,Opt> decrease(U a,U b,int bits){if(b>=a)return {"",{}};
 // ceil(0.95 * 2^bits), floor(0.05 * 2^bits): exact integer thresholds.
 U top=bits==32?4080218932ULL:17524406870024074036ULL, bottom=bits==32?214748364ULL:922337203685477580ULL;
 if((bits==32||bits==64)&&a>=top&&b<=bottom){U max=bits==32?UINT32_MAX:UM;return {"possible_wrap_"+std::to_string(bits),max-a+1+b};}return {"counter_decrease_reset_or_wrap_unknown",{}};}
Interval compare(const Sample&a,const Sample&b){Interval r;double dt=b.seconds-a.seconds;r.duration=dt;
 if(!std::isfinite(dt)||dt<=0){r.status="invalid_time";r.duration=0;return r;}
 if(!valid(b.c)){r.status="observation_gap";return r;}if(!valid(a.c)){r.status="baseline_reestablished";return r;}
 if(a.c.identity!=b.c.identity){r.status=a.c.identity.empty()||b.c.identity.empty()?"identity_visibility_changed":"interface_changed";return r;}
 if(a.c.bits!=b.c.bits){r.status="counter_width_changed";return r;}
 auto re=decrease(a.c.rx,b.c.rx,b.c.bits),te=decrease(a.c.tx,b.c.tx,b.c.bits);r.rxevent=re.first;r.rxwrap=re.second;r.txevent=te.first;r.txwrap=te.second;
 if(!re.first.empty()||!te.first.empty()){r.status="counter_discontinuity";return r;}r.rx=b.c.rx-a.c.rx;r.tx=b.c.tx-a.c.tx;
 if(!std::isfinite(double(*r.rx)/dt)||!std::isfinite(double(*r.tx)/dt)){r.status="invalid_time";r.rx.reset();r.tx.reset();return r;}
 r.status=b.c.identity.empty()?"observed_identity_unknown":"observed";return r;}
std::string add_decimal(std::string a,std::string b){std::string out;int carry=0;while(!a.empty()||!b.empty()||carry){int x=carry;if(!a.empty()){x+=a.back()-'0';a.pop_back();}if(!b.empty()){x+=b.back()-'0';b.pop_back();}out+=char('0'+x%10);carry=x/10;}std::reverse(out.begin(),out.end());return out.empty()?"0":out;}
struct Session {std::string backend;std::vector<Sample> samples;};
std::string json(const Session&s){std::ostringstream o;o<<std::setprecision(17)<<"{\"schema\":1,\"backend\":"<<escape(s.backend)<<",\"interface\":\"selected-interface\",\"samples\":[";bool comma=false;
 for(auto &x:s.samples){if(comma)o<<',';comma=true;o<<"{\"seconds\":"<<x.seconds<<",\"status\":"<<escape(x.c.status)<<",\"rx_counter\":"<<(valid(x.c)?std::to_string(x.c.rx):"null")<<",\"tx_counter\":"<<(valid(x.c)?std::to_string(x.c.tx):"null")<<",\"counter_bits\":"<<(x.c.bits?std::to_string(x.c.bits):"null")<<",\"identity_available\":"<<(x.c.identity.empty()?"false":"true")<<'}';}
 o<<"],\"intervals\":[";comma=false;std::string rx="0",tx="0";int good=0,bad=0,unknown=0;double dt=0;
 auto num=[](Opt v){return v?std::to_string(*v):"null";};auto str=[](const std::string&v){return v.empty()?std::string("null"):escape(v);};
 for(size_t i=1;i<s.samples.size();++i){auto r=compare(s.samples[i-1],s.samples[i]);if(comma)o<<',';comma=true;o<<"{\"seconds\":"<<s.samples[i].seconds<<",\"duration\":"<<r.duration<<",\"status\":"<<escape(r.status)<<",\"rx_bytes\":"<<num(r.rx)<<",\"tx_bytes\":"<<num(r.tx)<<",\"rx_bytes_per_second\":";if(r.rx)o<<double(*r.rx)/r.duration;else o<<"null";o<<",\"tx_bytes_per_second\":";if(r.tx)o<<double(*r.tx)/r.duration;else o<<"null";o<<",\"rx_event\":"<<str(r.rxevent)<<",\"tx_event\":"<<str(r.txevent)<<",\"rx_possible_wrap_bytes\":"<<num(r.rxwrap)<<",\"tx_possible_wrap_bytes\":"<<num(r.txwrap)<<'}';
 if(r.rx&&r.tx){++good;unknown+=(r.status=="observed_identity_unknown");dt+=r.duration;rx=add_decimal(rx,std::to_string(*r.rx));tx=add_decimal(tx,std::to_string(*r.tx));}else ++bad;}
 o<<"],\"totals\":{\"observed_rx_bytes\":"<<rx<<",\"observed_tx_bytes\":"<<tx<<",\"observed_seconds\":"<<dt<<",\"observed_intervals\":"<<good<<",\"excluded_intervals\":"<<bad<<",\"identity_unknown_intervals\":"<<unknown<<"},\"note\":\"Only valid observed intervals; not billing. Resets, possible wraps, gaps excluded.\"}";return o.str();}
std::vector<std::vector<std::string>> csv(const std::string&s){std::vector<std::vector<std::string>> rows;std::vector<std::string> row;std::string cell;bool quote=false,after=false;for(size_t i=0;i<s.size();++i){char c=s[i];if(quote){if(c=='"'){if(i+1<s.size()&&s[i+1]=='"'){cell+='"';++i;}else{quote=false;after=true;}}else cell+=c;continue;}
 if(c=='\r'&&(i+1<s.size()&&s[i+1]=='\n'))continue;
 if(c==','||c=='\n'){row.push_back(cell);cell.clear();after=false;if(c=='\n'){if(row.size()!=1||!row[0].empty())rows.push_back(row);row.clear();if(rows.size()>1001)throw std::runtime_error("row cap");}continue;}
 if(after)throw std::runtime_error("malformed CSV");if(c=='"'&&cell.empty()){quote=true;}else if(c=='"')throw std::runtime_error("malformed CSV");else cell+=c;}
 if(quote)throw std::runtime_error("unterminated CSV quote");if(!cell.empty()||!row.empty()||after){row.push_back(cell);rows.push_back(row);}return rows;}
Session import_csv(const fs::path&p,int bits){if(bits!=0&&bits!=32&&bits!=64)throw std::runtime_error("counter width 32 or 64 only");auto st=fs::symlink_status(p);if(!fs::is_regular_file(st)||fs::is_symlink(st)||fs::file_size(p)>256*1024)throw std::runtime_error("select small regular CSV");
#ifdef _WIN32
 if(GetFileAttributesW(p.c_str())&FILE_ATTRIBUTE_REPARSE_POINT)throw std::runtime_error("reparse file refused");
#endif
 std::ifstream f(p,std::ios::binary);if(!f)throw std::runtime_error("cannot read CSV");std::string raw(256*1024+1,'\0');f.read(raw.data(),raw.size());raw.resize(size_t(f.gcount()));if(raw.size()>256*1024)throw std::runtime_error("CSV cap");if(raw.compare(0,3,"\xef\xbb\xbf")==0)raw.erase(0,3);auto rows=csv(raw);if(rows.size()<2||rows.size()>1001)throw std::runtime_error("CSV rows 1..1000");bool hasid=rows[0]==std::vector<std::string>{"seconds","rx_bytes","tx_bytes","identity"};if(!hasid&&rows[0]!=std::vector<std::string>{"seconds","rx_bytes","tx_bytes"})throw std::runtime_error("CSV header seconds,rx_bytes,tx_bytes[,identity]");
 Session s{"manual-csv",{}};double prev=-1;for(size_t i=1;i<rows.size();++i){auto&r=rows[i];if(r.size()!=(hasid?4:3))throw std::runtime_error("CSV column count");double t=realv(r[0]);if(t<0||t>1e12||t<=prev)throw std::runtime_error("time must increase");std::string id=hasid?r[3]:"";if(id.size()>128||std::any_of(id.begin(),id.end(),[](unsigned char c){return c<32;}))throw std::runtime_error("invalid identity");Counter c{"ok",uintv(r[1]),uintv(r[2]),id,bits};if(!valid(c))throw std::runtime_error("width exceeded");s.samples.push_back({t,c});prev=t;}return s;}
#ifdef _WIN32
std::string utf8(const wchar_t*s){int n=WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,s,-1,nullptr,0,nullptr,nullptr);if(n<=0)return {};std::string r(n,'\0');WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,s,-1,r.data(),n,nullptr,nullptr);r.pop_back();return r;}
std::wstring wide(const std::string&s){int n=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s.c_str(),-1,nullptr,0);if(n<=0)return {};std::wstring r(n,L'\0');MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s.c_str(),-1,r.data(),n);r.pop_back();return r;}
#endif
std::vector<std::string> list_interfaces(){std::vector<std::string> r;
#ifdef _WIN32
 PMIB_IF_TABLE2 table=nullptr;if(GetIfTable2(&table)!=NO_ERROR)return r;for(ULONG i=0;i<table->NumEntries&&i<4096;++i)r.push_back(utf8(table->Table[i].Alias));FreeMibTable(table);
#elif defined(__linux__)
 std::error_code ec;for(auto&i:fs::directory_iterator("/sys/class/net",ec)){r.push_back(i.path().filename().string());if(r.size()>=4096)break;}
#endif
 std::sort(r.begin(),r.end());r.erase(std::unique(r.begin(),r.end()),r.end());return r;}
Counter read_counter(const std::string&name){
#ifdef _WIN32
 PMIB_IF_TABLE2 table=nullptr;auto e=GetIfTable2(&table);if(e!=NO_ERROR)return {e==ERROR_ACCESS_DENIED?"permission_denied":"unavailable"};Counter c{"missing"};bool found=false;for(ULONG i=0;i<table->NumEntries&&i<4096;++i){auto&r=table->Table[i];if(utf8(r.Alias)==name){if(found){c={"read_error"};break;}found=true;c={"ok",r.InOctets,r.OutOctets,std::to_string(r.InterfaceLuid.Value)+":"+std::to_string(r.InterfaceIndex),64};}}FreeMibTable(table);return c;
#elif defined(__linux__)
 if(name.empty()||name=="."||name==".."||name.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.:-")!=std::string::npos)return {"read_error"};
 auto p=fs::path("/sys/class/net")/name;auto read=[&](const char*f){std::ifstream s(p/f);std::string v;if(!(s>>v))throw std::runtime_error("read failed");return v;};try{auto id=read("ifindex");auto rx=uintv(read("statistics/rx_bytes")),tx=uintv(read("statistics/tx_bytes"));if(id!=read("ifindex"))return {"read_error"};return {"ok",rx,tx,id,64};}catch(...){return {fs::exists(p)?"read_error":"missing"};}
#else
 return {"unavailable"};
#endif
}
Session monitor(const std::string&name,int n,double delay,std::atomic<bool>&stop){if(n<1||n>240||delay<1||delay>3600||!std::isfinite(delay))throw std::runtime_error("samples 1..240, interval 1..3600");auto names=list_interfaces();if(std::find(names.begin(),names.end(),name)==names.end())throw std::runtime_error("select an exact existing interface");
#ifdef _WIN32
 Session s{"windows-iphelper",{}};
#else
 Session s{"linux-sysfs",{}};
#endif
 auto start=Clock::now();for(int i=0;i<n&&!stop;++i){auto c=read_counter(name);if(stop)break;s.samples.push_back({std::chrono::duration<double>(Clock::now()-start).count(),c});if(i+1<n){auto end=Clock::now()+std::chrono::duration<double>(delay);while(!stop&&Clock::now()<end)std::this_thread::sleep_for(std::chrono::milliseconds(25));}}return s;}
std::string plain(const Session&s){std::ostringstream o;std::string rx="0",tx="0";int good=0,bad=0;for(size_t i=1;i<s.samples.size();++i){auto r=compare(s.samples[i-1],s.samples[i]);if(r.rx&&r.tx){++good;rx=add_decimal(rx,std::to_string(*r.rx));tx=add_decimal(tx,std::to_string(*r.tx));}else ++bad;}o<<"Observed session: "<<s.samples.size()<<" samples. Only measured intervals; not billing.\nCounted RX "<<rx<<" bytes | TX "<<tx<<" bytes | observed "<<good<<" | excluded "<<bad<<"\n";for(size_t i=1;i<s.samples.size();++i){auto r=compare(s.samples[i-1],s.samples[i]);o<<std::fixed<<std::setprecision(3)<<s.samples[i].seconds<<" s  "<<r.status;if(r.rx&&r.tx)o<<"  RX "<<*r.rx<<" bytes ("<<double(*r.rx)/r.duration<<" B/s) TX "<<*r.tx<<" bytes ("<<double(*r.tx)/r.duration<<" B/s)";if(r.rxwrap)o<<"  possible RX wrap "<<*r.rxwrap;if(r.txwrap)o<<"  possible TX wrap "<<*r.txwrap;o<<'\n';}return o.str();}
#ifdef _WIN32
HWND gcombo,gcount,gdelay,gout,gstart,gstop,gbrowse,gsave,gbits,grefresh,gchart,gcopy;std::atomic<bool> gcancel{false};std::thread gworker;Session gsession;bool gactive=false;
std::wstring gettext(HWND h){int n=GetWindowTextLengthW(h);std::wstring s(n+1,L'\0');GetWindowTextW(h,s.data(),n+1);s.resize(n);return s;}
std::wstring win_lines(std::string s){std::string t;for(char c:s){if(c=='\n')t+='\r';t+=c;}return wide(t);}
void controls(bool active){gactive=active;for(HWND h:{gcombo,gcount,gdelay,gstart,gbrowse,gbits,grefresh})EnableWindow(h,!active);EnableWindow(gstop,active);EnableWindow(gsave,!active&&!gsession.samples.empty());EnableWindow(gcopy,!active&&!gsession.samples.empty());if(gchart)InvalidateRect(gchart,nullptr,TRUE);}
void refresh(){SendMessageW(gcombo,CB_RESETCONTENT,0,0);for(auto&s:list_interfaces()){auto w=wide(s);SendMessageW(gcombo,CB_ADDSTRING,0,(LPARAM)w.c_str());}SendMessageW(gcombo,CB_SETCURSEL,0,0);}
void show(const std::string&s){auto w=win_lines(s);SetWindowTextW(gout,w.c_str());}
void copy_win(HWND owner){auto text=wide(plain(gsession));if(!OpenClipboard(owner))return;if(EmptyClipboard()){auto h=GlobalAlloc(GMEM_MOVEABLE,(text.size()+1)*sizeof(wchar_t));if(h){auto p=GlobalLock(h);if(p){std::memcpy(p,text.c_str(),(text.size()+1)*sizeof(wchar_t));GlobalUnlock(h);if(!SetClipboardData(CF_UNICODETEXT,h))GlobalFree(h);}else GlobalFree(h);}}CloseClipboard();}
void draw_rates(HDC dc,RECT rect){FillRect(dc,&rect,(HBRUSH)(COLOR_WINDOW+1));SetBkMode(dc,TRANSPARENT);TextOutW(dc,rect.left+6,rect.top+4,L"RX (blue) / TX (green) bytes/s",29);if(gactive||gsession.samples.size()<2)return;double high=1;std::vector<Interval> iv;for(size_t i=1;i<gsession.samples.size();++i){auto r=compare(gsession.samples[i-1],gsession.samples[i]);if(r.rx&&r.tx)high=std::max({high,double(*r.rx)/r.duration,double(*r.tx)/r.duration});iv.push_back(r);}int left=rect.left+6,top=rect.top+26,right=rect.right-10,bottom=rect.bottom-8;if(right<=left||bottom<=top)return;for(int series=0;series<2;++series){HPEN pen=CreatePen(PS_SOLID,2,series?RGB(35,145,80):RGB(45,110,210));auto old=SelectObject(dc,pen);bool have=false;for(size_t i=0;i<iv.size();++i){auto&r=iv[i];if(!r.rx||!r.tx){have=false;continue;}int x=left+int(double(right-left)*i/std::max<size_t>(1,iv.size()-1));int y=bottom-int(double(bottom-top)*(double(series?*r.tx:*r.rx)/r.duration)/high);if(have)LineTo(dc,x,y);else{MoveToEx(dc,x,y,nullptr);LineTo(dc,x+1,y);}have=true;}SelectObject(dc,old);DeleteObject(pen);}}
void save_win(HWND owner){wchar_t path[32768]{};OPENFILENAMEW f{};f.lStructSize=sizeof f;f.hwndOwner=owner;f.lpstrFilter=L"JSON report\0*.json\0\0";f.lpstrFile=path;f.nMaxFile=32768;f.lpstrDefExt=L"json";f.Flags=OFN_OVERWRITEPROMPT|OFN_NOCHANGEDIR;if(!GetSaveFileNameW(&f))return;HANDLE h=CreateFileW(path,GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);if(h==INVALID_HANDLE_VALUE){MessageBoxW(owner,L"Cannot create new file. Existing data not overwritten.",L"NetBudget",MB_OK|MB_ICONWARNING);return;}auto data=json(gsession);DWORD n=0;BOOL ok=WriteFile(h,data.data(),DWORD(data.size()),&n,nullptr);CloseHandle(h);if(!ok||n!=data.size())MessageBoxW(owner,L"Report write failed.",L"NetBudget",MB_OK|MB_ICONERROR);}
LRESULT CALLBACK wnd(HWND w,UINT m,WPARAM wp,LPARAM lp){switch(m){case WM_CREATE:{auto mk=[&](const wchar_t*c,const wchar_t*t,DWORD st,int x,int y,int width,int h,int id=0){auto hnd=CreateWindowExW(0,c,t,WS_CHILD|WS_VISIBLE|st,x,y,width,h,w,(HMENU)(INT_PTR)id,GetModuleHandleW(nullptr),nullptr);SendMessageW(hnd,WM_SETFONT,(WPARAM)GetStockObject(DEFAULT_GUI_FONT),TRUE);return hnd;};mk(L"STATIC",L"NETBUDGET 0.2 | Read-only interface byte counters",0,16,12,670,24);gcombo=mk(L"COMBOBOX",L"",CBS_DROPDOWNLIST|WS_VSCROLL,16,45,300,220,10);grefresh=mk(L"BUTTON",L"List interfaces",0,325,45,130,26,11);mk(L"STATIC",L"Samples",0,16,82,70,24);gcount=mk(L"EDIT",L"12",WS_BORDER,85,80,65,25,12);mk(L"STATIC",L"Seconds",0,165,82,70,24);gdelay=mk(L"EDIT",L"5",WS_BORDER,235,80,65,25,13);gstart=mk(L"BUTTON",L"Start session",0,325,80,130,26,14);gstop=mk(L"BUTTON",L"Stop",0,465,80,80,26,15);gbrowse=mk(L"BUTTON",L"Open manual CSV",0,16,118,145,26,16);gbits=mk(L"COMBOBOX",L"",CBS_DROPDOWNLIST,170,118,110,140,17);for(auto s:{L"Unknown",L"32-bit",L"64-bit"})SendMessageW(gbits,CB_ADDSTRING,0,(LPARAM)s);SendMessageW(gbits,CB_SETCURSEL,0,0);gsave=mk(L"BUTTON",L"Save JSON",0,325,118,130,26,18);gcopy=mk(L"BUTTON",L"Copy summary",0,465,118,130,26,20);gout=mk(L"EDIT",L"Choose an interface or CSV. No monitoring starts automatically.",WS_BORDER|ES_MULTILINE|ES_READONLY|WS_VSCROLL|WS_HSCROLL,16,158,730,240,19);gchart=mk(L"STATIC",L"",SS_OWNERDRAW|WS_BORDER,16,406,730,145,21);refresh();controls(false);return 0;}
 case WM_SIZE:if(gout){int h=std::max(100,int(HIWORD(lp))-330),width=std::max(100,int(LOWORD(lp))-32);MoveWindow(gout,16,158,width,h,TRUE);MoveWindow(gchart,16,166+h,width,145,TRUE);}return 0;case WM_DRAWITEM:if(wp==21){auto*d=reinterpret_cast<DRAWITEMSTRUCT*>(lp);draw_rates(d->hDC,d->rcItem);return TRUE;}break;
 case WM_COMMAND:switch(LOWORD(wp)){case 11:refresh();break;case 14:if(!gactive){try{auto name=utf8(gettext(gcombo).c_str());int n=std::stoi(gettext(gcount));double dt=std::stod(gettext(gdelay));if(n<1||n>240||dt<1||dt>3600||!std::isfinite(dt))throw std::runtime_error("invalid session");if(!gsession.samples.empty()&&MessageBoxW(w,L"Replace previous in-memory session?",L"NetBudget",MB_YESNO)!=IDYES)break;gcancel=false;controls(true);show("Sampling local counters...");gworker=std::thread([name,n,dt,w]{try{gsession=monitor(name,n,dt,gcancel);PostMessageW(w,WM_APP+1,0,0);}catch(...){PostMessageW(w,WM_APP+1,1,0);}});}catch(...){MessageBoxW(w,L"Select an interface and valid sample count/interval.",L"NetBudget",MB_OK);}}break;case 15:gcancel=true;break;case 16:if(!gactive){wchar_t path[32768]{};OPENFILENAMEW f{};f.lStructSize=sizeof f;f.hwndOwner=w;f.lpstrFilter=L"CSV\0*.csv\0\0";f.lpstrFile=path;f.nMaxFile=32768;f.Flags=OFN_FILEMUSTEXIST|OFN_NOCHANGEDIR;if(GetOpenFileNameW(&f)){try{auto choice=SendMessageW(gbits,CB_GETCURSEL,0,0);auto s=import_csv(path,choice==1?32:choice==2?64:0);gsession=std::move(s);show(plain(gsession));controls(false);}catch(...){MessageBoxW(w,L"Invalid CSV or file unavailable.",L"NetBudget",MB_OK|MB_ICONERROR);}}}break;case 18:if(!gactive)save_win(w);break;case 20:if(!gactive)copy_win(w);break;}return 0;
 case WM_APP+1:if(gworker.joinable())gworker.join();controls(false);show(wp?"Monitoring failed.":plain(gsession));return 0;
 case WM_CLOSE:gcancel=true;if(gworker.joinable())gworker.join();DestroyWindow(w);return 0;case WM_DESTROY:PostQuitMessage(0);return 0;}return DefWindowProcW(w,m,wp,lp);}
int gui(){WNDCLASSW c{};c.lpfnWndProc=wnd;c.hInstance=GetModuleHandleW(nullptr);c.lpszClassName=L"NetBudgetNative";c.hCursor=LoadCursorW(nullptr,IDC_ARROW);c.hbrBackground=(HBRUSH)(COLOR_WINDOW+1);if(!RegisterClassW(&c))return 2;HWND w=CreateWindowW(c.lpszClassName,L"NetBudget 0.2 - Local counters",WS_OVERLAPPEDWINDOW,CW_USEDEFAULT,CW_USEDEFAULT,810,620,nullptr,nullptr,c.hInstance,nullptr);if(!w)return 2;ShowWindow(w,SW_SHOW);MSG msg;while(GetMessageW(&msg,nullptr,0,0)>0){TranslateMessage(&msg);DispatchMessageW(&msg);}return 0;}
#else
int gui(){std::cerr<<"Native GUI currently Windows only; use CLI.\n";return 2;}
#endif
void check(bool v,const char*m){if(!v)throw std::runtime_error(m);}
void selftest(){Sample a{0,{"ok",4294967250ULL,100,"a",32}},b{5,{"ok",20,200,"a",32}};auto r=compare(a,b);check(r.rxwrap&&*r.rxwrap==66,"wrap32");check(!r.rx,"wrap excluded");check(decrease(UM-20,10,64).second==31,"wrap64");b.c.rx=4294967290ULL;r=compare(a,b);check(r.rx==40&&r.tx==100,"deltas");b.c.identity="b";check(compare(a,b).status=="interface_changed","identity");b.c.identity="";check(compare(a,b).status=="identity_visibility_changed","visibility");b.c.status="missing";check(compare(a,b).status=="observation_gap","gap");check(compare(b,a).status=="invalid_time","time");check(add_decimal("18446744073709551615","18446744073709551615")=="36893488147419103230","exact totals");Session s{"manual",{a,b}};check(json(s).find("\"identity\":")==std::string::npos,"redaction");check(csv("a,b\n\"x,y\",z\n")[1][0]=="x,y","quoted CSV");std::cout<<"Self-test passed (11 assertions)\n";}
int run(std::vector<std::string> a){try{if(a.empty()){
#ifdef _WIN32
 return gui();
#else
 a.push_back("--help");
#endif
 }if(a[0]=="--help"){std::cout<<"netbudget gui | list | monitor INTERFACE [--samples N --interval S --json] | analyze CSV [--counter-bits 32|64 --json] | --self-test\n";return 0;}if(a[0]=="--self-test"){selftest();return 0;}if(a[0]=="gui"||a[0]=="--gui")return gui();if(a[0]=="list"){auto v=list_interfaces();for(auto&x:v)std::cout<<x<<'\n';return v.empty()?1:0;}if(a.size()<2)throw std::runtime_error("missing interface or CSV");int bits=0,n=12;double delay=5;bool j=false;for(size_t i=2;i<a.size();++i){if(a[i]=="--json")j=true;else if(i+1<a.size()&&a[i]=="--counter-bits"){auto x=uintv(a[++i]);if(x!=32&&x!=64)throw std::runtime_error("counter width");bits=int(x);}else if(i+1<a.size()&&a[i]=="--samples"){auto x=uintv(a[++i]);if(x>240||x<1)throw std::runtime_error("sample count");n=int(x);}else if(i+1<a.size()&&a[i]=="--interval")delay=realv(a[++i]);else throw std::runtime_error("unknown option");}Session s;if(a[0]=="analyze")s=import_csv(fs::u8path(a[1]),bits);else if(a[0]=="monitor"){std::atomic<bool> stop{false};s=monitor(a[1],n,delay,stop);}else throw std::runtime_error("unknown command");std::cout<<(j?json(s):plain(s))<<'\n';return s.samples.empty()||std::any_of(s.samples.begin(),s.samples.end(),[](auto&x){return !valid(x.c);})?1:0;}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 2;}}
int entry(int argc,char**argv){std::vector<std::string>a;
#ifdef _WIN32
 int n=0;auto v=CommandLineToArgvW(GetCommandLineW(),&n);if(v){for(int i=1;i<n;++i)a.push_back(utf8(v[i]));LocalFree(v);}else return 2;
#else
 for(int i=1;i<argc;++i)a.emplace_back(argv[i]);
#endif
 return run(a);}

#if defined(_WIN32) && defined(DESKTOP_ENTRY)
int WINAPI WinMain(HINSTANCE,HINSTANCE,LPSTR,int){return entry(0,nullptr);}
#else
int main(int argc,char**argv){return entry(argc,argv);}
#endif
