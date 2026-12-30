#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <map>
#include <sstream>
#include <stdexcept>
#include <string>
#include <tuple>
#include <thread>
#include <vector>
#ifdef _WIN32
#include <windows.h>
#include <setupapi.h>
#include <cfgmgr32.h>
#include <commdlg.h>
#include <shellapi.h>
#else
#include <unistd.h>
#include <fcntl.h>
#endif
namespace fs=std::filesystem;
constexpr size_t MAX=4096, FILECAP=4*1024*1024;
struct Device{std::string key,vendor,product,manufacturer,label,topology,speed,revision,max_power,state;bool root=false;};
struct Snapshot{std::string backend;bool complete=false;std::vector<Device> devices;};
std::string clean(std::string s,size_t cap=240){std::string out;for(size_t i=0;i<s.size()&&out.size()<cap;){unsigned char b=s[i];if(b<128){out+=(b<32||b==127)?'?':char(b);++i;continue;}int n=b>=0xc2&&b<=0xdf?2:b>=0xe0&&b<=0xef?3:b>=0xf0&&b<=0xf4?4:0;bool ok=n&&i+size_t(n)<=s.size();if(ok){for(int j=1;j<n;++j)if((static_cast<unsigned char>(s[i+j])&0xc0)!=0x80)ok=false;unsigned char a=s[i+1];if((b==0xe0&&a<0xa0)||(b==0xed&&a>=0xa0)||(b==0xf0&&a<0x90)||(b==0xf4&&a>=0x90))ok=false;}if(!ok){out+='?';++i;}else{if(out.size()+size_t(n)>cap)break;out+=s.substr(i,n);i+=n;}}return out;}
std::string esc(const std::string&s){std::string r="\"";for(unsigned char c:s){if(c=='"'||c=='\\'){r+='\\';r+=char(c);}else if(c<32||c==127){char b[7];std::snprintf(b,sizeof b,"\\u%04x",c);r+=b;}else r+=char(c);}return r+'"';}
bool hex4(const std::string&s){return s.size()==4&&s.find_first_not_of("0123456789abcdefABCDEF")==std::string::npos;}
std::string lower(std::string s){for(char&c:s)if(c>='A'&&c<='Z')c=char(c+32);return s;}
std::string valid_speed(std::string s){if(s.empty()||s.size()>24||s.find_first_not_of("0123456789.")!=std::string::npos)return {};try{size_t n=0;double v=std::stod(s,&n);if(n==s.size()&&std::isfinite(v)&&v>0&&v<=1000000)return s;}catch(...){}return {};}
std::string read_attr(const fs::path&p){std::ifstream f(p,std::ios::binary);if(!f)return {};std::string s(1025,'\0');f.read(s.data(),s.size());s.resize(size_t(f.gcount()));if(s.size()>1024)return {};while(!s.empty()&&(s.back()=='\r'||s.back()=='\n'))s.pop_back();return clean(s);}
Snapshot sysfs(const fs::path&base,std::atomic<bool>&cancel){Snapshot s{"linux-sysfs",true,{}};std::error_code err;fs::directory_iterator it(base,err),end;if(err){s.complete=false;return s;}size_t visited=0;for(;it!=end&&!cancel;it.increment(err)){if(err){s.complete=false;break;}if(++visited>MAX){s.complete=false;break;}auto name=it->path().filename().string();if(name.find(':')!=std::string::npos)continue;bool root=name.rfind("usb",0)==0&&name.size()>3&&name.substr(3).find_first_not_of("0123456789")==std::string::npos;if(!root&&(name.empty()||name.find_first_not_of("0123456789-.")!=std::string::npos||name.find('-')==std::string::npos))continue;auto p=it->path();auto vendor=read_attr(p/"idVendor"),product=read_attr(p/"idProduct");if(!hex4(vendor)||!hex4(product)){s.complete=false;continue;}Device d;d.key=name;d.vendor=lower(vendor);d.product=lower(product);d.manufacturer=read_attr(p/"manufacturer");d.label=read_attr(p/"product");d.topology=name;d.speed=root?"":valid_speed(read_attr(p/"speed"));d.revision=read_attr(p/"version");d.max_power=read_attr(p/"bMaxPower");auto auth=read_attr(p/"authorized");d.state=auth=="1"?"authorized":auth=="0"?"not-authorized":"";d.root=root;s.devices.push_back(std::move(d));}
 if(err||cancel)s.complete=false;std::sort(s.devices.begin(),s.devices.end(),[](auto&a,auto&b){return a.key<b.key;});return s;}
#ifdef _WIN32
std::string utf8(const wchar_t*s){int n=WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,s,-1,nullptr,0,nullptr,nullptr);if(n<=0)return {};std::string r(n,'\0');WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,s,-1,r.data(),n,nullptr,nullptr);r.pop_back();return r;}
std::wstring wide(const std::string&s){int n=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s.c_str(),-1,nullptr,0);if(n<=0)return {};std::wstring r(n,L'\0');MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s.c_str(),-1,r.data(),n);r.pop_back();return r;}
std::string prop(HDEVINFO h,SP_DEVINFO_DATA&d,DWORD code){DWORD type=0,bytes=0;SetupDiGetDeviceRegistryPropertyW(h,&d,code,&type,nullptr,0,&bytes);if(!bytes||bytes>16384||bytes%sizeof(wchar_t))return {};std::vector<wchar_t> b(bytes/sizeof(wchar_t)+1,0);if(!SetupDiGetDeviceRegistryPropertyW(h,&d,code,&type,reinterpret_cast<PBYTE>(b.data()),bytes,&bytes)||(type!=REG_SZ&&type!=REG_MULTI_SZ))return {};b.back()=0;return clean(utf8(b.data()));}
#endif
Snapshot capture(std::atomic<bool>&cancel){
#ifdef _WIN32
 Snapshot s{"windows-setupapi",true,{}};HDEVINFO h=SetupDiGetClassDevsW(nullptr,L"USB",nullptr,DIGCF_PRESENT|DIGCF_ALLCLASSES);if(h==INVALID_HANDLE_VALUE){s.complete=false;return s;}for(DWORD i=0;i<MAX&&!cancel;++i){SP_DEVINFO_DATA d{};d.cbSize=sizeof d;if(!SetupDiEnumDeviceInfo(h,i,&d)){if(GetLastError()!=ERROR_NO_MORE_ITEMS)s.complete=false;break;}wchar_t id[4096]{};if(!SetupDiGetDeviceInstanceIdW(h,&d,id,4096,nullptr)){s.complete=false;continue;}std::string instance=lower(utf8(id));auto slash=instance.find('\\',4);std::string kind=instance.substr(0,slash); // Never retain trailing serial-bearing instance component.
 if(kind.find("&mi_")!=std::string::npos)continue;bool root=kind.rfind("usb\\root_hub",0)==0;auto vid=kind.find("vid_"),pid=kind.find("pid_");if(!root&&(vid==std::string::npos||pid==std::string::npos))continue;Device row;row.root=root;if(vid!=std::string::npos&&vid+8<=kind.size()&&hex4(kind.substr(vid+4,4)))row.vendor=kind.substr(vid+4,4);if(pid!=std::string::npos&&pid+8<=kind.size()&&hex4(kind.substr(pid+4,4)))row.product=kind.substr(pid+4,4);
 row.label=prop(h,d,SPDRP_FRIENDLYNAME);if(row.label.empty())row.label=prop(h,d,SPDRP_DEVICEDESC);row.manufacturer=prop(h,d,SPDRP_MFG);
 row.topology=prop(h,d,0x00000023 /* SPDRP_LOCATION_PATHS */);if(row.topology.empty())row.topology=prop(h,d,SPDRP_LOCATION_INFORMATION);row.key=(root?"root:":"usb:")+row.vendor+":"+row.product+":"+row.topology;ULONG status=0,problem=0;auto cr=CM_Get_DevNode_Status(&status,&problem,d.DevInst,0);if(cr==CR_SUCCESS)row.state=(status&DN_HAS_PROBLEM)?"problem-"+std::to_string(problem):"present";row.speed="";s.devices.push_back(std::move(row));if(i==MAX-1)s.complete=false;}
 SetupDiDestroyDeviceInfoList(h);if(cancel)s.complete=false;return s;
#elif defined(__linux__)
 return sysfs("/sys/bus/usb/devices",cancel);
#else
 return {"unsupported",false,{}};
#endif
}
std::vector<std::string> fields(const Device&d){return {d.key,d.vendor,d.product,d.manufacturer,d.label,d.topology,d.speed,d.revision,d.max_power,d.state,d.root?"1":"0"};}
std::string json(const Snapshot&s){std::ostringstream o;o<<"{\"schema\":2,\"backend\":"<<esc(s.backend)<<",\"complete\":"<<(s.complete?"true":"false")<<",\"devices\":[";bool comma=false;for(auto&d:s.devices){if(comma)o<<',';comma=true;o<<"\n[";bool c=false;for(auto&v:fields(d)){if(c)o<<',';c=true;o<<esc(v);}o<<']';}o<<"\n]}";return o.str();}
struct Cursor{const std::string&s;size_t p=0;void ws(){while(p<s.size()&&(s[p]==' '||s[p]=='\t'||s[p]=='\n'||s[p]=='\r'))++p;}void take(char c){ws();if(p==s.size()||s[p++]!=c)throw std::runtime_error("invalid snapshot JSON");}bool test(char c){ws();if(p<s.size()&&s[p]==c){++p;return true;}return false;}void literal(const char*t){ws();std::string x=t;if(s.compare(p,x.size(),x))throw std::runtime_error("invalid snapshot");p+=x.size();}
 std::string str(){take('"');std::string r;while(p<s.size()){char c=s[p++];if(c=='"')return r;if(c=='\\'){if(p==s.size())break;c=s[p++];if(c=='"'||c=='\\'||c=='/')r+=c;else if(c=='u'){if(p+4>s.size())break;std::string h=s.substr(p,4);if(h.find_first_not_of("0123456789abcdefABCDEF")!=std::string::npos)throw std::runtime_error("bad escape");unsigned n=std::stoul(h,nullptr,16);p+=4;if(n>=0xd800&&n<=0xdfff)throw std::runtime_error("unsupported surrogate escape");if(n<128)r+=char(n);else if(n<2048){r+=char(0xc0|(n>>6));r+=char(0x80|(n&63));}else{r+=char(0xe0|(n>>12));r+=char(0x80|((n>>6)&63));r+=char(0x80|(n&63));}}else throw std::runtime_error("unsupported escape");}else if(static_cast<unsigned char>(c)<32)throw std::runtime_error("control in JSON");else r+=c;if(r.size()>1024)throw std::runtime_error("field cap");}throw std::runtime_error("unterminated string");}
 void key(const char*k){if(str()!=k)throw std::runtime_error("unexpected key");take(':');}};
Snapshot parse(const std::string&raw){if(raw.size()>FILECAP)throw std::runtime_error("snapshot size cap");Cursor c{raw};c.take('{');c.key("schema");c.literal("2");c.take(',');c.key("backend");Snapshot s;s.backend=c.str();if(s.backend!="linux-sysfs"&&s.backend!="windows-setupapi"&&s.backend!="unsupported")throw std::runtime_error("unknown backend");c.take(',');c.key("complete");c.ws();if(c.p<raw.size()&&raw[c.p]=='t'){c.literal("true");s.complete=true;}else c.literal("false");c.take(',');c.key("devices");c.take('[');if(!c.test(']')){do{if(s.devices.size()>=MAX)throw std::runtime_error("snapshot row cap");c.take('[');std::vector<std::string>v;for(int i=0;i<11;++i){if(i)c.take(',');v.push_back(c.str());}c.take(']');for(auto&x:v)if(x!=clean(x,1024))throw std::runtime_error("snapshot contains control");if(v[0].empty()||(!v[1].empty()&&!hex4(v[1]))||(!v[2].empty()&&!hex4(v[2]))||(v[10]!="0"&&v[10]!="1")||(!v[6].empty()&&valid_speed(v[6]).empty())||(v[10]=="1"&&!v[6].empty()))throw std::runtime_error("invalid device data");s.devices.push_back({v[0],v[1],v[2],v[3],v[4],v[5],v[6],v[7],v[8],v[9],v[10]=="1"});}while(c.test(','));c.take(']');}c.take('}');c.ws();if(c.p!=raw.size())throw std::runtime_error("trailing data");return s;}
Snapshot load(const fs::path&p){auto st=fs::symlink_status(p);if(!fs::is_regular_file(st)||fs::is_symlink(st)||fs::file_size(p)>FILECAP)throw std::runtime_error("select small regular snapshot");
#ifdef _WIN32
 if(GetFileAttributesW(p.c_str())&FILE_ATTRIBUTE_REPARSE_POINT)throw std::runtime_error("reparse file refused");
#endif
 std::ifstream f(p,std::ios::binary);if(!f)throw std::runtime_error("snapshot unavailable");std::string raw(FILECAP+1,'\0');f.read(raw.data(),raw.size());raw.resize(size_t(f.gcount()));return parse(raw);}
struct Diff{std::vector<Device>added,removed;std::vector<std::pair<Device,Device>>changed;size_t common=0;bool comparable=false,ambiguous=false;};
Diff compare(const Snapshot&a,const Snapshot&b){Diff d;d.comparable=a.complete&&b.complete&&a.backend==b.backend;std::map<std::string,std::vector<Device>>x,y;for(auto&i:a.devices)x[i.key].push_back(i);for(auto&i:b.devices)y[i.key].push_back(i);for(auto&entry:x){auto&old=entry.second;auto&now=y[entry.first];bool group_ambiguous=old.size()>1||now.size()>1;if(group_ambiguous)d.ambiguous=true;for(auto it=old.begin();it!=old.end();){auto found=std::find_if(now.begin(),now.end(),[&](auto&n){return fields(n)==fields(*it);});if(found!=now.end()){++d.common;now.erase(found);it=old.erase(it);}else ++it;}if(!old.empty()&&!now.empty()&&old.size()==1&&now.size()==1&&!group_ambiguous){d.changed.push_back({old[0],now[0]});old.clear();now.clear();}d.removed.insert(d.removed.end(),old.begin(),old.end());}
 for(auto&entry:y){if(entry.second.size()>1)d.ambiguous=true;d.added.insert(d.added.end(),entry.second.begin(),entry.second.end());}return d;}
std::string one(const Device&d){return (d.root?"[Root hub] ":"")+d.vendor+":"+d.product+" "+d.label+" | "+d.topology+" | speed: "+(d.speed.empty()?"Unknown":d.speed+" Mbit/s")+" | revision: "+(d.revision.empty()?"Unknown":d.revision)+" | descriptor MaxPower: "+(d.max_power.empty()?"Unknown":d.max_power)+" | "+d.state;}
std::string plain(const Snapshot&s){std::ostringstream o;o<<s.backend<<" | "<<(s.complete?"complete query":"incomplete inventory")<<" | "<<s.devices.size()<<" devices\nUnknown speed is not slow. No charging watts or throughput measured.\n";for(auto&d:s.devices)o<<one(d)<<'\n';return o.str();}
std::string plain(const Diff&d){std::ostringstream o;o<<(d.comparable?"Comparable capture backend":"Different backend or incomplete: interpret cautiously")<<" | "<<d.common<<" identical, +"<<d.added.size()<<" -"<<d.removed.size()<<" changed "<<d.changed.size()<<"\nDevice topology may be ambiguous; differences do not prove cable causation.\n";if(d.ambiguous)o<<"Duplicate keys; unmatched repeated devices shown as added/removed.\n";for(auto&x:d.added)o<<"+ "<<one(x)<<'\n';for(auto&x:d.removed)o<<"- "<<one(x)<<'\n';for(auto&x:d.changed)o<<"~ Before: "<<one(x.first)<<"\n  After: "<<one(x.second)<<'\n';return o.str();}
bool export_new(const fs::path&p,const std::string&s){
#ifdef _WIN32
 HANDLE h=CreateFileW(p.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);if(h==INVALID_HANDLE_VALUE)return false;DWORD n=0;BOOL ok=WriteFile(h,s.data(),DWORD(s.size()),&n,nullptr);CloseHandle(h);return ok&&n==s.size();
#else
 int fd=open(p.c_str(),O_WRONLY|O_CREAT|O_EXCL,0600);if(fd<0)return false;size_t n=0;while(n<s.size()){auto w=write(fd,s.data()+n,s.size()-n);if(w<=0){close(fd);return false;}n+=size_t(w);}return close(fd)==0;
#endif
}
#ifdef _WIN32
HWND gscan,gbase,gload,gcompare,gsave,gstop,gout;std::atomic<bool>gcancel{false};std::thread gworker;Snapshot gcurrent,gbaseline;bool ghave=false,gbhave=false,gactive=false;
void show(std::string s){std::string t;for(char c:s){if(c=='\n')t+='\r';t+=c;}auto w=wide(t);SetWindowTextW(gout,w.c_str());}
void enabled(bool on){gactive=on;EnableWindow(gscan,!on);EnableWindow(gstop,on);EnableWindow(gbase,!on&&ghave);EnableWindow(gload,!on);EnableWindow(gcompare,!on&&ghave&&gbhave);EnableWindow(gsave,!on&&ghave);}
void start(HWND w){if(gactive)return;gcancel=false;enabled(true);show("Capturing local USB metadata, no transfers...");gworker=std::thread([w]{try{gcurrent=capture(gcancel);PostMessageW(w,WM_APP+1,0,0);}catch(...){PostMessageW(w,WM_APP+1,1,0);}});}
void save(HWND w){wchar_t path[32768]{};OPENFILENAMEW f{};f.lStructSize=sizeof f;f.hwndOwner=w;f.lpstrFilter=L"JSON snapshot\0*.json\0\0";f.lpstrFile=path;f.nMaxFile=32768;f.lpstrDefExt=L"json";f.Flags=OFN_OVERWRITEPROMPT|OFN_NOCHANGEDIR;if(GetSaveFileNameW(&f)&&!export_new(path,json(gcurrent)))MessageBoxW(w,L"Cannot create new file; existing files not overwritten.",L"CableCheck",MB_OK|MB_ICONERROR);}
void open_base(HWND w){wchar_t path[32768]{};OPENFILENAMEW f{};f.lStructSize=sizeof f;f.hwndOwner=w;f.lpstrFilter=L"JSON snapshot\0*.json\0\0";f.lpstrFile=path;f.nMaxFile=32768;f.Flags=OFN_FILEMUSTEXIST|OFN_NOCHANGEDIR;if(GetOpenFileNameW(&f)){try{gbaseline=load(path);gbhave=true;enabled(false);show("Loaded baseline. Capture current and compare.\n"+plain(gbaseline));}catch(const std::exception&e){MessageBoxW(w,wide(e.what()).c_str(),L"CableCheck",MB_OK|MB_ICONERROR);}}}
LRESULT CALLBACK wnd(HWND w,UINT m,WPARAM wp,LPARAM lp){switch(m){case WM_CREATE:{auto mk=[&](const wchar_t*c,const wchar_t*t,DWORD st,int x,int y,int width,int h,int id=0){auto hnd=CreateWindowExW(0,c,t,WS_CHILD|WS_VISIBLE|st,x,y,width,h,w,(HMENU)(INT_PTR)id,GetModuleHandleW(nullptr),nullptr);SendMessageW(hnd,WM_SETFONT,(WPARAM)GetStockObject(DEFAULT_GUI_FONT),TRUE);return hnd;};mk(L"STATIC",L"CABLECHECK 0.2 | USB snapshot comparison",0,16,12,700,25);mk(L"STATIC",L"Speed is Unknown unless reported by the OS. No charging watts or throughput measured.",0,16,40,730,24);gscan=mk(L"BUTTON",L"Capture now",0,16,73,125,28,10);gstop=mk(L"BUTTON",L"Stop",0,150,73,75,28,11);gbase=mk(L"BUTTON",L"Set baseline",0,235,73,120,28,12);gload=mk(L"BUTTON",L"Load baseline",0,365,73,120,28,13);gcompare=mk(L"BUTTON",L"Compare",0,495,73,90,28,14);gsave=mk(L"BUTTON",L"Save JSON",0,595,73,110,28,15);gout=mk(L"EDIT",L"Capture a baseline before changing cable or port. Eject storage devices safely.",WS_BORDER|ES_MULTILINE|ES_READONLY|WS_VSCROLL|WS_HSCROLL,16,115,730,430,16);enabled(false);return 0;}
 case WM_SIZE:if(gout)MoveWindow(gout,16,115,std::max(100,int(LOWORD(lp))-32),std::max(100,int(HIWORD(lp))-131),TRUE);return 0;
 case WM_COMMAND:switch(LOWORD(wp)){case 10:start(w);break;case 11:gcancel=true;break;case 12:if(ghave&&!gactive){gbaseline=gcurrent;gbhave=true;enabled(false);show("Baseline captured. Safely change cable/port, capture again, compare.\n"+plain(gbaseline));}break;case 13:if(!gactive)open_base(w);break;case 14:if(ghave&&gbhave&&!gactive)show(plain(compare(gbaseline,gcurrent)));break;case 15:if(ghave&&!gactive)save(w);break;}return 0;
 case WM_APP+1:if(gworker.joinable())gworker.join();ghave=!wp;enabled(false);show(wp?"Capture failed.":plain(gcurrent));return 0;
 case WM_CLOSE:gcancel=true;if(gworker.joinable())gworker.join();DestroyWindow(w);return 0;case WM_DESTROY:PostQuitMessage(0);return 0;}return DefWindowProcW(w,m,wp,lp);}
int gui(){WNDCLASSW c{};c.lpfnWndProc=wnd;c.hInstance=GetModuleHandleW(nullptr);c.lpszClassName=L"CableCheckNative";c.hCursor=LoadCursorW(nullptr,IDC_ARROW);c.hbrBackground=(HBRUSH)(COLOR_WINDOW+1);if(!RegisterClassW(&c))return 2;HWND w=CreateWindowW(c.lpszClassName,L"CableCheck 0.2",WS_OVERLAPPEDWINDOW,CW_USEDEFAULT,CW_USEDEFAULT,810,620,nullptr,nullptr,c.hInstance,nullptr);if(!w)return 2;ShowWindow(w,SW_SHOW);MSG msg;while(GetMessageW(&msg,nullptr,0,0)>0){TranslateMessage(&msg);DispatchMessageW(&msg);}return 0;}
#else
int gui(){std::cerr<<"Native GUI currently Windows only; use CLI.\n";return 2;}
#endif
void check(bool v,const char*m){if(!v)throw std::runtime_error(m);}
void selftest(){check(valid_speed("480")=="480"&&valid_speed("1.5")=="1.5","speed");check(valid_speed("nan").empty()&&valid_speed("0").empty(),"unknown speed");check(hex4("abcd")&&!hex4("abcz"),"VID PID");Device d{"1-1","1234","abcd","Test","Demo","1-1","480","2.00","100mA","authorized",false};Snapshot a{"linux-sysfs",true,{d}};auto r=parse(json(a));check(r.devices.size()==1&&fields(r.devices[0])==fields(d),"roundtrip");auto b=a;b.devices[0].speed="5000";auto diff=compare(a,b);check(diff.changed.size()==1&&diff.comparable,"speed change");b.devices[0].key="1-2";diff=compare(a,b);check(diff.removed.size()==1&&diff.added.size()==1,"port move");b.complete=false;check(!compare(a,b).comparable,"partial comparison");b=a;b.devices.push_back(d);check(compare(a,b).ambiguous,"ambiguous repeated key");bool bad=false;try{parse(json(a)+"x");}catch(...){bad=true;}check(bad,"trailing JSON");check(clean("a\x01" "b")=="a?b","control text");
 auto path=fs::temp_directory_path()/("cablecheck-fixture-"+std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));if(!fs::create_directory(path))throw std::runtime_error("temp fixture");try{for(auto name:{"1-1","1-1:1.0","usb1"}){fs::create_directory(path/name);for(auto pat:{std::pair<const char*,const char*>("idVendor","1234"),{"idProduct","abcd"},{"product","Synthetic"},{"speed","480"},{"serial","DO_NOT_READ"}}){std::ofstream f(path/name/pat.first);f<<pat.second;}}std::atomic<bool>c{false};auto s=sysfs(path,c);check(s.devices.size()==2,"interface excluded");check(s.devices[1].root&&s.devices[1].speed.empty(),"root speed unknown");check(json(s).find("DO_NOT_READ")==std::string::npos,"serial omitted");c=true;check(!sysfs(path,c).complete,"cancel");fs::remove_all(path);}catch(...){fs::remove_all(path);throw;}std::cout<<"Self-test passed (14 assertions)\n";}
int run(std::vector<std::string>a){try{if(a.empty()){
#ifdef _WIN32
 return gui();
#else
 a.push_back("--help");
#endif
 }if(a[0]=="--help"){std::cout<<"cablecheck --gui | scan [--json --save FILE] | compare BEFORE AFTER | --self-test\n";return 0;}if(a[0]=="--gui"||a[0]=="gui")return gui();if(a[0]=="--self-test"){selftest();return 0;}if(a[0]=="compare"){if(a.size()!=3)throw std::runtime_error("compare requires two snapshots");auto d=compare(load(fs::u8path(a[1])),load(fs::u8path(a[2])));std::cout<<plain(d);return d.comparable?0:1;}if(a[0]!="scan")throw std::runtime_error("unknown command");bool j=false;std::string save;for(size_t i=1;i<a.size();++i){if(a[i]=="--json")j=true;else if(i+1<a.size()&&a[i]=="--save")save=a[++i];else throw std::runtime_error("invalid option");}std::atomic<bool>cancel{false};auto s=capture(cancel);std::cout<<(j?json(s):plain(s))<<'\n';if(!save.empty()&&!export_new(fs::u8path(save),json(s)))throw std::runtime_error("cannot create new snapshot");return s.complete?0:1;}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 2;}}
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
