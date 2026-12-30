#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <optional>
#include <regex>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>
#ifdef _WIN32
#include <windows.h>
#include <commdlg.h>
#include <shellapi.h>
#else
#include <unistd.h>
#include <fcntl.h>
#include <signal.h>
#include <sys/wait.h>
#endif
namespace fs=std::filesystem;
using Clock=std::chrono::steady_clock;
using Num=std::optional<double>;
struct Mode{int width=0,height=0;Num hz;bool interlaced=false,active=false;};
struct Output{std::string label,source,status;Num scale,width_mm,height_mm,geo_x,geo_y,geo_width,geo_height;std::string enabled;std::vector<Mode>modes;};
struct Live{std::string status="unavailable";std::vector<Output>outputs;};
struct Edid{bool header=false,length=false,extensions=false,valid=false;int blocks=0,expected=0;std::vector<bool>checksums;std::string manufacturer,version;int product=-1;Num width_mm,height_mm,depth;std::vector<Mode>timings;};
std::string esc(const std::string&s){std::string r="\"";for(unsigned char c:s){if(c=='"'||c=='\\'){r+='\\';r+=char(c);}else if(c<32||c==127){char b[7];std::snprintf(b,sizeof b,"\\u%04x",c);r+=b;}else r+=char(c);}return r+'"';}
std::string num(Num v){if(!v)return "null";std::ostringstream o;o<<std::setprecision(9)<<*v;return o.str();}
std::string shown(Num v,const char*u){if(!v)return "Unknown";std::ostringstream o;o<<std::setprecision(7)<<*v<<' '<<u;return o.str();}
std::string trim(std::string s){auto a=s.find_first_not_of(" \t\r\n");if(a==std::string::npos)return {};return s.substr(a,s.find_last_not_of(" \t\r\n")-a+1);}
bool safe_name(const std::string&s){return !s.empty()&&s.size()<=100&&s.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.:-") == std::string::npos;}
std::optional<Mode> dtd(const unsigned char*p){int clock=p[0]+256*p[1];if(!clock)return {};int h=p[2]+((p[4]&0xf0)<<4),hb=p[3]+((p[4]&15)<<8),v=p[5]+((p[7]&0xf0)<<4),vb=p[6]+((p[7]&15)<<8);if(h<=0||v<=0||hb<=0||vb<=0)return {};bool inter=(p[17]&128)!=0;Mode m{h,v,{},inter,false};if(!inter){double hz=clock*10000.0/(double(h+hb)*(v+vb));if(std::isfinite(hz)&&hz>0&&hz<=2000)m.hz=hz;}return m;}
Edid parse_edid(const std::vector<unsigned char>&b){Edid e;e.length=!b.empty()&&b.size()%128==0&&b.size()<=32768;e.blocks=int(b.size()/128);if(b.size()<128||b.size()>32768)return e;const unsigned char magic[]={0,255,255,255,255,255,255,0};e.header=std::equal(magic,magic+8,b.begin());e.expected=1+b[126];e.extensions=e.length&&e.blocks==e.expected;for(int i=0;i<e.blocks;++i){unsigned sum=0;for(int j=0;j<128;++j)sum+=b[i*128+j];e.checksums.push_back((sum&255)==0);}e.valid=e.header&&e.length&&e.extensions&&std::all_of(e.checksums.begin(),e.checksums.end(),[](bool v){return v;});
 if(!e.header||e.checksums.empty()||!e.checksums[0])return e;int code=(b[8]<<8)|b[9];for(int i:{10,5,0}){int c=(code>>i)&31;if(c<1||c>26){e.manufacturer.clear();break;}e.manufacturer+=char('A'+c-1);}e.product=b[10]+256*b[11];e.version=std::to_string(b[18])+"."+std::to_string(b[19]);if(b[21]&&b[22]){e.width_mm=int(b[21])*10;e.height_mm=int(b[22])*10;}if((b[20]&128)&&b[18]==1&&b[19]>=4){int depth=(b[20]>>4)&7;if(depth>=1&&depth<=6)e.depth=4+2*depth;}
 for(int i=38;i<54;i+=2){if((b[i]==1&&b[i+1]==1)||b[i]==0)continue;int w=(b[i]+31)*8,ratio=b[i+1]>>6,h=0;if(ratio==0)h=b[18]==1&&b[19]<3?w:int(std::lround(w*10.0/16));else if(ratio==1)h=int(std::lround(w*3.0/4));else if(ratio==2)h=int(std::lround(w*4.0/5));else h=int(std::lround(w*9.0/16));e.timings.push_back({w,h,double(60+(b[i+1]&63)),false,false});}
 for(int i=54;i+18<=126;i+=18)if(auto m=dtd(&b[i]))e.timings.push_back(*m);
 for(int block=1;block<e.blocks&&block<e.expected&&e.timings.size()<512;++block){auto*p=&b[block*128];if(!e.checksums[block]||p[0]!=2)continue;int start=p[2];if(start<4||start>109)continue;for(int i=start;i+18<=127&&e.timings.size()<512;i+=18)if(auto m=dtd(p+i))e.timings.push_back(*m);}return e;}
Edid read_edid(const fs::path&p){auto st=fs::symlink_status(p);if(!fs::is_regular_file(st)||fs::is_symlink(st)||fs::file_size(p)>32768)throw std::runtime_error("select regular EDID binary up to 32768 bytes");
#ifdef _WIN32
 if(GetFileAttributesW(p.c_str())&FILE_ATTRIBUTE_REPARSE_POINT)throw std::runtime_error("reparse file refused");
#endif
 std::ifstream f(p,std::ios::binary);if(!f)throw std::runtime_error("cannot read file");std::vector<unsigned char>b(32769);f.read(reinterpret_cast<char*>(b.data()),b.size());b.resize(size_t(f.gcount()));if(b.size()>32768)throw std::runtime_error("EDID input cap");return parse_edid(b);}
std::vector<Output> parse_xrandr(const std::string&raw){std::vector<Output>out;std::istringstream f(raw);std::string line;Output*cur=nullptr;while(std::getline(f,line)){if(line.empty())continue;if(line[0]!=' '&&line[0]!='\t'){std::istringstream s(line);std::string name,state;s>>name>>state;cur=nullptr;if(state!="connected"||!safe_name(name)||out.size()>=64)continue;Output o;o.label=name;o.source="xrandr-session";o.status="connected";std::smatch m;if(std::regex_search(line,m,std::regex("([0-9]{1,5})x([0-9]{1,5})([+-][0-9]{1,6})([+-][0-9]{1,6})"))){o.geo_width=std::stoi(m[1]);o.geo_height=std::stoi(m[2]);o.geo_x=std::stoi(m[3]);o.geo_y=std::stoi(m[4]);}if(std::regex_search(line,m,std::regex("([0-9]{1,5})mm x ([0-9]{1,5})mm"))){auto w=std::stoi(m[1]),h=std::stoi(m[2]);if(w>0&&h>0){o.width_mm=w;o.height_mm=h;}}out.push_back(std::move(o));cur=&out.back();}else if(cur){auto t=trim(line);std::istringstream s(t);std::string mode,rate;s>>mode;std::smatch m;if(!std::regex_match(mode,m,std::regex("([0-9]{1,5})x([0-9]{1,5})(i?)")))continue;int w=std::stoi(m[1]),h=std::stoi(m[2]);if(!w||!h)continue;while(s>>rate&&cur->modes.size()<512){bool active=rate.find('*')!=std::string::npos;rate.erase(std::remove_if(rate.begin(),rate.end(),[](char c){return c=='*'||c=='+';}),rate.end());try{size_t n=0;double v=std::stod(rate,&n);if(n==rate.size()&&std::isfinite(v)&&v>0&&v<=2000)cur->modes.push_back({w,h,v,m[3]=="i",active});}catch(...){}}}}return out;}
std::string read_attr(const fs::path&p){std::ifstream f(p);std::string s;std::getline(f,s);if(s.size()>128)return {};return trim(s);}
std::vector<Output> drm(const fs::path&p,std::atomic<bool>&cancel){std::vector<Output>out;std::error_code ec;for(fs::directory_iterator i(p,ec),end;i!=end&&!cancel&&out.size()<64;i.increment(ec)){if(ec)break;auto name=i->path().filename().string();if(!safe_name(name))continue;auto status=read_attr(i->path()/"status");if(status!="connected"&&status!="disconnected"&&status!="unknown")continue;Output o;o.label=name;o.source="drm-connector";o.status=status;auto en=read_attr(i->path()/"enabled");if(en=="enabled"||en=="disabled")o.enabled=en;std::ifstream f(i->path()/"modes");std::string s;while(o.modes.size()<512&&std::getline(f,s)){std::smatch m;if(std::regex_match(s,m,std::regex("([0-9]{1,5})x([0-9]{1,5})"))){int w=std::stoi(m[1]),h=std::stoi(m[2]);if(w>0&&h>0)o.modes.push_back({w,h,{},false,false});}}out.push_back(o);}return out;}

#ifdef __linux__
struct Query {std::string status,data;};
Query query(const std::vector<std::string>&args,int sec,std::atomic<bool>&cancel){if(cancel)return {"cancelled",{}};int p[2];if(pipe(p)<0)return {"unavailable",{}};std::vector<char*>av;for(auto&s:args)av.push_back(const_cast<char*>(s.c_str()));av.push_back(nullptr);pid_t child=fork();if(child==0){int null=open("/dev/null",O_RDONLY);if(null>=0){dup2(null,STDIN_FILENO);if(null>2)close(null);}close(p[0]);dup2(p[1],STDOUT_FILENO);dup2(p[1],STDERR_FILENO);if(p[1]>2)close(p[1]);execv(av[0],av.data());_exit(127);}close(p[1]);if(child<0){close(p[0]);return {"unavailable",{}};}fcntl(p[0],F_SETFL,fcntl(p[0],F_GETFL)|O_NONBLOCK);auto end=Clock::now()+std::chrono::seconds(sec);std::string out;bool done=false,eof=false;int st=0;while(!cancel&&Clock::now()<end){char b[8192];auto n=read(p[0],b,sizeof b);if(n>0){out.append(b,size_t(n));if(out.size()>1024*1024)break;}else if(n==0)eof=true;if(!done){auto w=waitpid(child,&st,WNOHANG);if(w==child)done=true;else if(w<0){done=true;st=-1;}}if(done&&eof)break;if(n<=0)std::this_thread::sleep_for(std::chrono::milliseconds(20));}close(p[0]);if(!done){kill(child,SIGKILL);waitpid(child,&st,0);}if(cancel)return {"cancelled",{}};if(!done||!eof||out.size()>1024*1024)return {"partial",{}};if(st>=0&&WIFEXITED(st)&&WEXITSTATUS(st)==0)return {"complete",out};if(out.find("Operation not permitted")!=std::string::npos||out.find("Permission denied")!=std::string::npos)return {"permission_denied",{}};return {"unavailable",{}};}
#endif
#ifdef _WIN32
std::string utf8(const wchar_t*s){int n=WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,s,-1,nullptr,0,nullptr,nullptr);if(n<=0)return {};std::string r(n,'\0');WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,s,-1,r.data(),n,nullptr,nullptr);r.pop_back();return r;}
std::wstring wide(const std::string&s){int n=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s.c_str(),-1,nullptr,0);if(n<=0)return {};std::wstring r(n,L'\0');MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s.c_str(),-1,r.data(),n);r.pop_back();return r;}
using ScaleFn=HRESULT(WINAPI*)(HMONITOR,int*);
struct EnumCtx{Live*live;std::atomic<bool>*cancel;ScaleFn scale;};
Mode windows_mode(const DEVMODEW&d,bool active){Mode m{int(d.dmPelsWidth),int(d.dmPelsHeight),{},(d.dmDisplayFlags&DM_INTERLACED)!=0,active};if(d.dmDisplayFrequency>1&&d.dmDisplayFrequency<=2000)m.hz=d.dmDisplayFrequency;return m;}
BOOL CALLBACK monitor_cb(HMONITOR mon,HDC,LPRECT,LPARAM data){auto*c=reinterpret_cast<EnumCtx*>(data);if(*c->cancel||c->live->outputs.size()>=64)return FALSE;try{MONITORINFOEXW info{};info.cbSize=sizeof info;if(!GetMonitorInfoW(mon,&info))return TRUE;Output x;x.label="display-"+std::to_string(c->live->outputs.size()+1);x.source="windows-session";x.status="observed";x.geo_x=info.rcMonitor.left;x.geo_y=info.rcMonitor.top;x.geo_width=info.rcMonitor.right-info.rcMonitor.left;x.geo_height=info.rcMonitor.bottom-info.rcMonitor.top;DEVMODEW current{};current.dmSize=sizeof current;if(EnumDisplaySettingsW(info.szDevice,ENUM_CURRENT_SETTINGS,&current)&&current.dmPelsWidth&&current.dmPelsHeight)x.modes.push_back(windows_mode(current,true));if(c->scale){int value=0;if(SUCCEEDED(c->scale(mon,&value))&&value>=100&&value<=500)x.scale=value;}
 for(DWORD i=0;i<512&&x.modes.size()<512&&!*c->cancel;++i){DEVMODEW d{};d.dmSize=sizeof d;if(!EnumDisplaySettingsW(info.szDevice,i,&d))break;auto m=windows_mode(d,false);if(m.width>0&&m.height>0)x.modes.push_back(m);}c->live->outputs.push_back(std::move(x));return TRUE;}catch(...){return FALSE;}}
#endif
Live capture(std::atomic<bool>&cancel){Live l;
#ifdef _WIN32
 HMODULE sh=LoadLibraryExW(L"Shcore.dll",nullptr,LOAD_LIBRARY_SEARCH_SYSTEM32);ScaleFn fn=sh?reinterpret_cast<ScaleFn>(GetProcAddress(sh,"GetScaleFactorForMonitor")):nullptr;EnumCtx ctx{&l,&cancel,fn};BOOL ok=EnumDisplayMonitors(nullptr,nullptr,monitor_cb,reinterpret_cast<LPARAM>(&ctx));if(sh)FreeLibrary(sh);l.status=cancel?"cancelled":l.outputs.empty()?"unavailable":ok?"observed":"partial";
#elif defined(__linux__)
 std::string path;for(auto p:{"/usr/bin/xrandr","/bin/xrandr"})if(access(p,X_OK)==0){path=p;break;}if(!path.empty()&&!cancel){auto q=query({path,"--current","--query"},4,cancel);if(q.status=="complete")l.outputs=parse_xrandr(q.data);}if(!cancel){auto v=drm("/sys/class/drm",cancel);for(auto&x:v){if(l.outputs.size()>=64)break;l.outputs.push_back(std::move(x));}}l.status=cancel?"cancelled":l.outputs.empty()?"unavailable":"observed";
#endif
 return l;}
std::string modes_json(const std::vector<Mode>&m){std::ostringstream o;o<<'[';bool comma=false;for(auto&x:m){if(comma)o<<',';comma=true;o<<"{\"width\":"<<x.width<<",\"height\":"<<x.height<<",\"refresh_hz\":"<<num(x.hz)<<",\"interlaced\":"<<(x.interlaced?"true":"false")<<",\"active\":"<<(x.active?"true":"false")<<'}';}o<<']';return o.str();}
std::string json(const Live&l){std::ostringstream o;o<<"{\"schema\":2,\"type\":\"live\",\"status\":"<<esc(l.status)<<",\"outputs\":[";bool comma=false;for(auto&x:l.outputs){if(comma)o<<',';comma=true;o<<"{\"label\":"<<esc(x.label)<<",\"source\":"<<esc(x.source)<<",\"status\":"<<esc(x.status)<<",\"scale_percent\":"<<num(x.scale)<<",\"width_mm\":"<<num(x.width_mm)<<",\"height_mm\":"<<num(x.height_mm)<<",\"geometry_x\":"<<num(x.geo_x)<<",\"geometry_y\":"<<num(x.geo_y)<<",\"geometry_width\":"<<num(x.geo_width)<<",\"geometry_height\":"<<num(x.geo_height)<<",\"connector_enabled\":"<<esc(x.enabled)<<",\"modes\":"<<modes_json(x.modes)<<'}';}o<<"],\"note\":\"OS evidence only; not measured scanout, HDR, VRR, latency or panel performance.\"}";return o.str();}
std::string json(const Edid&e){std::ostringstream o;o<<"{\"schema\":2,\"type\":\"edid\",\"valid\":"<<(e.valid?"true":"false")<<",\"header_valid\":"<<(e.header?"true":"false")<<",\"length_valid\":"<<(e.length?"true":"false")<<",\"extension_count_matches\":"<<(e.extensions?"true":"false")<<",\"blocks\":"<<e.blocks<<",\"expected_blocks\":"<<e.expected<<",\"checksums\":[";bool comma=false;for(auto x:e.checksums){if(comma)o<<',';comma=true;o<<(x?"true":"false");}o<<"],\"manufacturer\":"<<esc(e.manufacturer)<<",\"product_code\":"<<(e.product<0?"null":std::to_string(e.product))<<",\"version\":"<<esc(e.version)<<",\"width_mm\":"<<num(e.width_mm)<<",\"height_mm\":"<<num(e.height_mm)<<",\"digital_bit_depth\":"<<num(e.depth)<<",\"declared_timings\":"<<modes_json(e.timings)<<",\"note\":\"Declarations only. Checksum is not an authenticity or completeness proof.\"}";return o.str();}
std::string plain_modes(const std::vector<Mode>&m){std::ostringstream o;for(auto&x:m)o<<"  "<<(x.active?"[current] ":"")<<x.width<<'x'<<x.height<<(x.interlaced?" interlaced":"")<<"  "<<shown(x.hz,"Hz")<<'\n';return o.str();}
std::string plain(const Live&l,int selected=-1){std::ostringstream o;o<<l.status<<" | "<<l.outputs.size()<<" reported outputs\nOS evidence only. No settings changed.\n";for(size_t i=0;i<l.outputs.size();++i){if(selected>=0&&size_t(selected)!=i)continue;auto&x=l.outputs[i];o<<x.label<<" | "<<x.source<<" | "<<x.status<<" | scale "<<shown(x.scale,"%")<<" | size "<<shown(x.width_mm,"mm")<<" × "<<shown(x.height_mm,"mm")<<" | desktop geometry "<<shown(x.geo_width,"px")<<" × "<<shown(x.geo_height,"px")<<" @ "<<shown(x.geo_x,"")<<","<<shown(x.geo_y,"")<<(x.enabled.empty()?"":" | "+x.enabled)<<'\n'<<plain_modes(x.modes);}return o.str();}
std::string plain(const Edid&e){std::ostringstream o;o<<"EDID validation: "<<(e.valid?"passed":"failed / partial")<<" | blocks "<<e.blocks<<" expected "<<e.expected<<"\nHeader "<<(e.header?"OK":"invalid")<<" | length "<<(e.length?"OK":"invalid")<<" | extension count "<<(e.extensions?"OK":"invalid")<<"\n";for(size_t i=0;i<e.checksums.size();++i)o<<"Block "<<i<<": "<<(e.checksums[i]?"checksum OK":"checksum invalid")<<'\n';o<<"Manufacturer "<<e.manufacturer<<" | product "<<(e.product<0?"Unknown":std::to_string(e.product))<<" | version "<<e.version<<"\nSize "<<shown(e.width_mm,"mm")<<" × "<<shown(e.height_mm,"mm")<<" | digital depth "<<shown(e.depth,"bits")<<"\nDeclared timings, not current configuration:\n"<<plain_modes(e.timings);return o.str();}
bool export_new(const fs::path&p,const std::string&s){
#ifdef _WIN32
 HANDLE h=CreateFileW(p.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);if(h==INVALID_HANDLE_VALUE)return false;DWORD n=0;BOOL ok=WriteFile(h,s.data(),DWORD(s.size()),&n,nullptr);CloseHandle(h);return ok&&n==s.size();
#else
 int fd=open(p.c_str(),O_WRONLY|O_CREAT|O_EXCL,0600);if(fd<0)return false;size_t n=0;while(n<s.size()){auto w=write(fd,s.data()+n,s.size()-n);if(w<=0){close(fd);return false;}n+=size_t(w);}return close(fd)==0;
#endif
}
#ifdef _WIN32
HWND gscan,gedid,gstop,gsave,gselect,gout;std::atomic<bool>gcancel{false};std::thread gworker;Live glive;Edid ged;bool gactive=false,ghave=false,gis_edid=false;
void show(std::string s){std::string t;for(char c:s){if(c=='\n')t+='\r';t+=c;}auto w=wide(t);SetWindowTextW(gout,w.c_str());}
void enabled(bool on){gactive=on;EnableWindow(gscan,!on);EnableWindow(gedid,!on);EnableWindow(gstop,on);EnableWindow(gsave,!on&&ghave);EnableWindow(gselect,!on&&ghave&&!gis_edid);}
void refresh_select(){SendMessageW(gselect,CB_RESETCONTENT,0,0);SendMessageW(gselect,CB_ADDSTRING,0,(LPARAM)L"All outputs");for(auto&x:glive.outputs){auto w=wide(x.label+" ("+x.source+")");SendMessageW(gselect,CB_ADDSTRING,0,(LPARAM)w.c_str());}SendMessageW(gselect,CB_SETCURSEL,0,0);}
void start(HWND w){if(gactive)return;gcancel=false;enabled(true);show("Reading reported display modes only...");gworker=std::thread([w]{try{glive=capture(gcancel);PostMessageW(w,WM_APP+1,0,0);}catch(...){PostMessageW(w,WM_APP+1,1,0);}});}
void edid(HWND w){wchar_t path[32768]{};OPENFILENAMEW f{};f.lStructSize=sizeof f;f.hwndOwner=w;f.lpstrFilter=L"EDID binary\0*.edid;*.bin\0All files\0*.*\0\0";f.lpstrFile=path;f.nMaxFile=32768;f.Flags=OFN_FILEMUSTEXIST|OFN_NOCHANGEDIR;if(GetOpenFileNameW(&f)){try{ged=read_edid(path);gis_edid=true;ghave=true;enabled(false);show(plain(ged));}catch(const std::exception&e){MessageBoxW(w,wide(e.what()).c_str(),L"DisplayInfo",MB_OK|MB_ICONERROR);}}}
void save(HWND w){wchar_t path[32768]{};OPENFILENAMEW f{};f.lStructSize=sizeof f;f.hwndOwner=w;f.lpstrFilter=L"JSON report\0*.json\0\0";f.lpstrFile=path;f.nMaxFile=32768;f.lpstrDefExt=L"json";f.Flags=OFN_OVERWRITEPROMPT|OFN_NOCHANGEDIR;if(GetSaveFileNameW(&f)&&!export_new(path,gis_edid?json(ged):json(glive)))MessageBoxW(w,L"Cannot create new file; no overwrite.",L"DisplayInfo",MB_OK|MB_ICONERROR);}
LRESULT CALLBACK wnd(HWND w,UINT m,WPARAM wp,LPARAM lp){switch(m){case WM_CREATE:{auto mk=[&](const wchar_t*c,const wchar_t*t,DWORD st,int x,int y,int width,int h,int id=0){auto hnd=CreateWindowExW(0,c,t,WS_CHILD|WS_VISIBLE|st,x,y,width,h,w,(HMENU)(INT_PTR)id,GetModuleHandleW(nullptr),nullptr);SendMessageW(hnd,WM_SETFONT,(WPARAM)GetStockObject(DEFAULT_GUI_FONT),TRUE);return hnd;};mk(L"STATIC",L"DISPLAYINFO 0.2 | Read-only display and selected EDID metadata",0,16,12,800,25);gscan=mk(L"BUTTON",L"Refresh live report",0,16,45,145,28,10);gstop=mk(L"BUTTON",L"Cancel",0,170,45,85,28,11);gedid=mk(L"BUTTON",L"Open EDID binary",0,265,45,145,28,12);gsave=mk(L"BUTTON",L"Save JSON",0,420,45,110,28,13);gselect=mk(L"COMBOBOX",L"",CBS_DROPDOWNLIST,540,45,245,220,14);gout=mk(L"EDIT",L"No automatic capture. Select Refresh or an EDID binary; no display settings altered.",WS_BORDER|ES_MULTILINE|ES_READONLY|WS_VSCROLL|WS_HSCROLL,16,90,790,450,15);enabled(false);return 0;}
 case WM_SIZE:if(gout)MoveWindow(gout,16,90,std::max(100,int(LOWORD(lp))-32),std::max(100,int(HIWORD(lp))-106),TRUE);return 0;case WM_COMMAND:switch(LOWORD(wp)){case 10:start(w);break;case 11:gcancel=true;break;case 12:if(!gactive)edid(w);break;case 13:if(ghave&&!gactive)save(w);break;case 14:if(ghave&&!gactive&&!gis_edid&&HIWORD(wp)==CBN_SELCHANGE)show(plain(glive,int(SendMessageW(gselect,CB_GETCURSEL,0,0))-1));break;}return 0;
 case WM_APP+1:if(gworker.joinable())gworker.join();ghave=!wp;gis_edid=false;enabled(false);if(wp)show("Capture failed.");else{refresh_select();show(plain(glive));}return 0;case WM_CLOSE:gcancel=true;if(gworker.joinable())gworker.join();DestroyWindow(w);return 0;case WM_DESTROY:PostQuitMessage(0);return 0;}return DefWindowProcW(w,m,wp,lp);}
int gui(){WNDCLASSW c{};c.lpfnWndProc=wnd;c.hInstance=GetModuleHandleW(nullptr);c.lpszClassName=L"DisplayInfoNative";c.hCursor=LoadCursorW(nullptr,IDC_ARROW);c.hbrBackground=(HBRUSH)(COLOR_WINDOW+1);if(!RegisterClassW(&c))return 2;HWND w=CreateWindowW(c.lpszClassName,L"DisplayInfo 0.2",WS_OVERLAPPEDWINDOW,CW_USEDEFAULT,CW_USEDEFAULT,880,620,nullptr,nullptr,c.hInstance,nullptr);if(!w)return 2;ShowWindow(w,SW_SHOW);MSG msg;while(GetMessageW(&msg,nullptr,0,0)>0){TranslateMessage(&msg);DispatchMessageW(&msg);}return 0;}
#else
int gui(){std::cerr<<"Native GUI currently Windows only; use CLI.\n";return 2;}
#endif
void check(bool v,const char*m){if(!v)throw std::runtime_error(m);}
void checksum(std::vector<unsigned char>&b,size_t off=0){unsigned sum=0;for(size_t i=off;i<off+127;++i)sum+=b[i];b[off+127]=static_cast<unsigned char>(0-(sum&255));}
void selftest(){std::vector<unsigned char>b(128);unsigned char magic[]={0,255,255,255,255,255,255,0};std::copy(magic,magic+8,b.begin());b[8]=4;b[9]=67;b[10]=0x34;b[11]=0x12;b[12]=0xDE;b[13]=0xAD;b[14]=0xBE;b[15]=0xEF;b[18]=1;b[19]=4;b[20]=0xa0;b[21]=52;b[22]=29;for(int i=38;i<54;++i)b[i]=1;unsigned char timing[18]={0x02,0x3a,0x80,0x18,0x71,0x38,0x2d,0x40};std::copy(timing,timing+18,b.begin()+54);checksum(b);auto e=parse_edid(b);check(e.valid&&e.manufacturer=="ABC"&&e.product==0x1234,"EDID base");check(e.depth==8&&e.width_mm==520&&e.height_mm==290,"physical/depth");check(e.timings.size()==1&&e.timings[0].width==1920&&e.timings[0].height==1080&&e.timings[0].hz&&std::abs(*e.timings[0].hz-60)<0.1,"timing math");check(json(e).find("serial")==std::string::npos&&json(e).find("4022250974")==std::string::npos,"serial omitted");auto invalid=b;invalid[20]^=1;check(!parse_edid(invalid).valid&&parse_edid(invalid).manufacturer.empty(),"bad checksum no declarations");invalid=b;invalid.resize(127);check(!parse_edid(invalid).valid,"short input");invalid=b;invalid[126]=1;checksum(invalid);check(!parse_edid(invalid).valid&&parse_edid(invalid).manufacturer=="ABC","missing extension partial");auto ext=b;ext.resize(256);ext[126]=1;checksum(ext);ext[128]=2;ext[130]=4;std::copy(timing,timing+18,ext.begin()+132);checksum(ext,128);check(parse_edid(ext).timings.size()==2&&parse_edid(ext).valid,"CTA DTD");ext[200]=1;check(parse_edid(ext).timings.size()==1&&!parse_edid(ext).valid,"bad CTA excluded");auto inter=timing;inter[17]=128;auto m=dtd(inter);check(m&&m->interlaced&&!m->hz,"interlaced rate unknown");auto x=parse_xrandr("DP-1 connected primary 1920x1080+0+0 520mm x 290mm\n   1920x1080 60.00*+ 59.94\n   1280x720 60.00\nHDMI-1 disconnected\n");check(x.size()==1&&x[0].modes.size()==3&&x[0].modes[0].active,"xrandr modes");check(!x[0].scale&&x[0].width_mm==520&&x[0].geo_width==1920&&x[0].geo_x==0,"scale unknown, geometry separate");std::cout<<"Self-test passed (12 assertions)\n";}
int run(std::vector<std::string>a){try{if(a.empty()){
#ifdef _WIN32
 return gui();
#else
 a.push_back("--help");
#endif
 }if(a[0]=="--help"){std::cout<<"displayinfo gui | live [--json --output FILE] | edid --file FILE [--json --output FILE] | --self-test\n";return 0;}if(a[0]=="gui"||a[0]=="--gui")return gui();if(a[0]=="--self-test"){selftest();return 0;}bool j=false;std::string file,out;for(size_t i=1;i<a.size();++i){if(a[i]=="--json")j=true;else if(i+1<a.size()&&a[i]=="--file")file=a[++i];else if(i+1<a.size()&&a[i]=="--output")out=a[++i];else throw std::runtime_error("invalid option");}std::string doc,txt;bool ok=false;if(a[0]=="live"){std::atomic<bool>cancel{false};auto l=capture(cancel);doc=json(l);txt=plain(l);ok=!l.outputs.empty();}else if(a[0]=="edid"&&!file.empty()){auto e=read_edid(fs::u8path(file));doc=json(e);txt=plain(e);ok=e.valid;}else throw std::runtime_error("invalid command");if(out.empty())std::cout<<(j?doc:txt)<<'\n';else if(!export_new(fs::u8path(out),doc))throw std::runtime_error("cannot create new output");return ok?0:1;}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 2;}}
int entry(int argc,char**argv){std::vector<std::string>a;
#ifdef _WIN32
 int n=0;auto v=CommandLineToArgvW(GetCommandLineW(),&n);if(!v)return 2;for(int i=1;i<n;++i)a.push_back(utf8(v[i]));LocalFree(v);
#else
 for(int i=1;i<argc;++i)a.emplace_back(argv[i]);
#endif
 return run(a);}
#if defined(_WIN32) && defined(DESKTOP_ENTRY)
int WINAPI WinMain(HINSTANCE,HINSTANCE,LPSTR,int){return entry(0,nullptr);}
#else
int main(int argc,char**argv){return entry(argc,argv);}
#endif
