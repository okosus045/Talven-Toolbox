#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>
#ifdef _WIN32
#include <windows.h>
#include <mmdeviceapi.h>
#include <propsys.h>
#include <propidl.h>
#include <mmsystem.h>
#include <commdlg.h>
#include <shellapi.h>
#else
#include <unistd.h>
#include <fcntl.h>
#include <signal.h>
#include <sys/wait.h>
extern char** environ;
#endif
namespace fs=std::filesystem;
using Clock=std::chrono::steady_clock;
struct Endpoint{std::string id,name,flow,state="unknown";std::vector<std::string>roles;bool virt=false,monitor=false;};
struct Inventory{std::string backend;bool complete=false;std::vector<Endpoint> endpoints;std::vector<std::string>warnings;};
struct Diagnosis{Inventory inv;std::vector<std::string> findings;};
std::string trim(std::string s){auto a=s.find_first_not_of(" \t\r\n");if(a==std::string::npos)return {};return s.substr(a,s.find_last_not_of(" \t\r\n")-a+1);}
std::string lower(std::string s){for(char&c:s)if(c>='A'&&c<='Z')c=char(c+32);return s;}
std::string clean(std::string s,size_t cap=240){std::string out;for(size_t i=0;i<s.size()&&out.size()<cap;){unsigned char b=s[i];if(b<128){out+=(b<32||b==127)?'?':char(b);++i;continue;}int n=b>=0xc2&&b<=0xdf?2:b>=0xe0&&b<=0xef?3:b>=0xf0&&b<=0xf4?4:0;bool ok=n&&i+size_t(n)<=s.size();if(ok){for(int j=1;j<n;++j)if((static_cast<unsigned char>(s[i+j])&0xc0)!=0x80)ok=false;unsigned char a=s[i+1];if((b==0xe0&&a<0xa0)||(b==0xed&&a>=0xa0)||(b==0xf0&&a<0x90)||(b==0xf4&&a>=0x90))ok=false;}if(!ok){out+='?';++i;}else{if(out.size()+size_t(n)>cap)break;out+=s.substr(i,n);i+=n;}}return out;}
std::string esc(const std::string&s){std::string r="\"";for(unsigned char c:s){if(c=='"'||c=='\\'){r+='\\';r+=char(c);}else if(c<32||c==127){char b[7];std::snprintf(b,sizeof b,"\\u%04x",c);r+=b;}else r+=char(c);}return r+'"';}
bool virtual_hint(std::string s){s=lower(s);for(auto p:{"vb-audio","vb-cable","virtual audio","voicemeeter","blackhole","soundflower","null sink","null_sink","loopback","cable input","cable output","virtual cable","pipewire loopback"})if(s.find(p)!=std::string::npos)return true;return false;}
std::vector<Endpoint> parse_pulse(const std::string&raw,const std::string&flow,const std::string&def,bool&complete){std::vector<Endpoint>v;std::istringstream f(raw);std::string line;Endpoint e;e.flow=flow;bool active=false;
 auto push=[&]{if(!active)return;if(e.id.empty()){complete=false;return;}if(v.size()>=256){complete=false;return;}if(e.name.empty())e.name="Unnamed endpoint";e.virt=virtual_hint(e.name+" "+e.id);if(e.flow=="capture"&&e.id.size()>=8&&e.id.substr(e.id.size()-8)==".monitor")e.monitor=true;if(!def.empty()&&e.id==def)e.roles.push_back("default");v.push_back(e);};
 while(std::getline(f,line)){auto t=trim(line);if(t.rfind(flow=="render"?"Sink #":"Source #",0)==0){push();active=true;e=Endpoint{};e.flow=flow;continue;}if(!active)continue;if(t.rfind("Name:",0)==0)e.id=trim(t.substr(5));else if(t.rfind("Description:",0)==0)e.name=clean(trim(t.substr(12)));else if(t.rfind("State:",0)==0){auto state=lower(trim(t.substr(6)));if(state=="running"||state=="idle"||state=="suspended")e.state=state;}else if(flow=="capture"&&t.rfind("Monitor of Sink:",0)==0){auto val=lower(trim(t.substr(16)));if(!val.empty()&&val!="n/a"&&val!="4294967295")e.monitor=true;}else if(flow=="capture"&&t=="device.class = \"monitor\"")e.monitor=true;}
 push();if(!trim(raw).empty()&&!active)complete=false;if((def.empty()&&!v.empty())||(!def.empty()&&std::none_of(v.begin(),v.end(),[&](auto&x){return x.id==def;})))complete=false;return v;}
Diagnosis analyze(Inventory inv){Diagnosis d{std::move(inv),{}};auto add=[&](std::string s){if(std::find(d.findings.begin(),d.findings.end(),s)==d.findings.end())d.findings.push_back(s);};if(!d.inv.complete)add("inventory_incomplete");for(std::string flow:{"render","capture"}){bool available=false,unknown=false,hasdefault=false;std::map<std::string,std::string>roles;for(auto&e:d.inv.endpoints)if(e.flow==flow){if(!e.monitor&&(e.state=="active"||e.state=="running"||e.state=="idle"||e.state=="suspended"))available=true;if(!e.monitor&&e.state=="unknown")unknown=true;if(!e.roles.empty()){hasdefault=true;if(e.state=="disabled"||e.state=="unplugged"||e.state=="not_present")add(flow+"_default_not_available");if(e.virt)add(flow+"_default_virtual");if(e.monitor)add(flow+"_default_monitor");for(auto&r:e.roles)roles[r]=e.id;}}if(!available)add(d.inv.complete&&!unknown?"no_"+flow+"_available":flow+"_availability_unknown");if(available&&!hasdefault)add(flow+"_default_unknown");if(roles.count("communications")&&roles.count("multimedia")&&roles["communications"]!=roles["multimedia"])add(flow+"_communication_default_differs");}
 for(auto&e:d.inv.endpoints){if(e.virt)add("virtual_cable_routing_hint");if(e.state=="unknown")add("endpoint_state_unknown");}if(d.findings.empty())add("no_obvious_endpoint_issue");add("app_routing_not_observed");return d;}
#ifdef _WIN32
std::string utf8(const wchar_t*s){int n=WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,s,-1,nullptr,0,nullptr,nullptr);if(n<=0)return {};std::string r(n,'\0');WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,s,-1,r.data(),n,nullptr,nullptr);r.pop_back();return r;}
std::wstring wide(const std::string&s){int n=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s.c_str(),-1,nullptr,0);if(n<=0)return {};std::wstring r(n,L'\0');MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s.c_str(),-1,r.data(),n);r.pop_back();return r;}
std::string state(DWORD s){switch(s){case DEVICE_STATE_ACTIVE:return "active";case DEVICE_STATE_DISABLED:return "disabled";case DEVICE_STATE_NOTPRESENT:return "not_present";case DEVICE_STATE_UNPLUGGED:return "unplugged";default:return "unknown";}}
std::string device_id(IMMDevice*p){LPWSTR id=nullptr;if(FAILED(p->GetId(&id))||!id)return {};auto result=utf8(id);CoTaskMemFree(id);return result;}
std::string name(IMMDevice*p){IPropertyStore*store=nullptr;if(FAILED(p->OpenPropertyStore(STGM_READ,&store))||!store)return "Unnamed endpoint";const PROPERTYKEY key={{0xa45c254e,0xdf1c,0x4efd,{0x80,0x20,0x67,0xd1,0x46,0xa8,0x50,0xe0}},14};PROPVARIANT v{};std::string out;if(SUCCEEDED(store->GetValue(key,&v))&&v.vt==VT_LPWSTR&&v.pwszVal)out=clean(utf8(v.pwszVal));PropVariantClear(&v);store->Release();return out.empty()?"Unnamed endpoint":out;}
Inventory windows_inventory(std::atomic<bool>&cancel){Inventory inv{"windows-mmdevice",true,{},{}};HRESULT init=CoInitializeEx(nullptr,COINIT_MULTITHREADED);if(FAILED(init)){inv.complete=false;inv.warnings.push_back("backend_unavailable");return inv;}struct COM{~COM(){CoUninitialize();}}com;
 const CLSID cls={0xbcde0395,0xe52f,0x467c,{0x8e,0x3d,0xc4,0x57,0x92,0x91,0x69,0x2e}};const IID iid={0xa95664d2,0x9614,0x4f35,{0xa7,0x46,0xde,0x8d,0xb6,0x36,0x17,0xe6}};IMMDeviceEnumerator*en=nullptr;if(FAILED(CoCreateInstance(cls,nullptr,CLSCTX_INPROC_SERVER,iid,reinterpret_cast<void**>(&en)))||!en){inv.complete=false;inv.warnings.push_back("backend_unavailable");return inv;}struct Guard{IMMDeviceEnumerator*p;~Guard(){p->Release();}}guard{en};
 for(auto flow:{eRender,eCapture}){if(cancel)break;std::string direction=flow==eRender?"render":"capture";std::map<std::string,std::vector<std::string>>defaults;for(auto role:{eConsole,eMultimedia,eCommunications}){if(cancel)break;IMMDevice*p=nullptr;HRESULT h=en->GetDefaultAudioEndpoint(flow,role,&p);if(SUCCEEDED(h)&&p){auto id=device_id(p);if(!id.empty())defaults[id].push_back(role==eConsole?"console":role==eMultimedia?"multimedia":"communications");else inv.complete=false;p->Release();}else if(h!=HRESULT_FROM_WIN32(ERROR_NOT_FOUND)){inv.complete=false;inv.warnings.push_back(direction+"_default_query_failed");}}
 IMMDeviceCollection*col=nullptr;if(FAILED(en->EnumAudioEndpoints(flow,DEVICE_STATEMASK_ALL,&col))||!col){inv.complete=false;inv.warnings.push_back(direction+"_query_failed");continue;}UINT count=0;if(FAILED(col->GetCount(&count))){inv.complete=false;col->Release();continue;}if(count>256)inv.complete=false;for(UINT i=0;i<count&&i<256&&!cancel;++i){IMMDevice*p=nullptr;if(FAILED(col->Item(i,&p))||!p){inv.complete=false;continue;}Endpoint e;e.id=device_id(p);e.name=name(p);e.flow=direction;DWORD st=0;if(SUCCEEDED(p->GetState(&st)))e.state=state(st);else inv.complete=false;e.virt=virtual_hint(e.name);auto it=defaults.find(e.id);if(it!=defaults.end()){e.roles=it->second;defaults.erase(it);}if(e.id.empty())inv.complete=false;inv.endpoints.push_back(std::move(e));p->Release();}if(!defaults.empty()){inv.complete=false;inv.warnings.push_back(direction+"_default_not_in_inventory");}col->Release();}
 if(cancel){inv.complete=false;inv.warnings.push_back("cancelled");}return inv;}
#endif

#ifdef __linux__
struct Query {std::string status,data;};
Query query(const std::vector<std::string>&args,int sec,std::atomic<bool>&cancel){if(cancel)return {"cancelled",{}};int p[2];if(pipe(p)<0)return {"unavailable",{}};std::vector<char*>av;for(auto&s:args)av.push_back(const_cast<char*>(s.c_str()));av.push_back(nullptr);std::vector<std::string> env;for(char**e=environ;*e;++e)if(std::string(*e).rfind("LC_ALL=",0)!=0)env.emplace_back(*e);env.emplace_back("LC_ALL=C");std::vector<char*>ev;for(auto&e:env)ev.push_back(e.data());ev.push_back(nullptr);pid_t child=fork();if(child==0){int null=open("/dev/null",O_RDONLY);if(null>=0){dup2(null,STDIN_FILENO);if(null>2)close(null);}close(p[0]);dup2(p[1],STDOUT_FILENO);dup2(p[1],STDERR_FILENO);if(p[1]>2)close(p[1]);execve(av[0],av.data(),ev.data());_exit(127);}close(p[1]);if(child<0){close(p[0]);return {"unavailable",{}};}fcntl(p[0],F_SETFL,fcntl(p[0],F_GETFL)|O_NONBLOCK);auto end=Clock::now()+std::chrono::seconds(sec);std::string out;bool done=false,eof=false;int st=0;while(!cancel&&Clock::now()<end){char b[8192];auto n=read(p[0],b,sizeof b);if(n>0){out.append(b,size_t(n));if(out.size()>1024*1024)break;}else if(n==0)eof=true;if(!done){auto w=waitpid(child,&st,WNOHANG);if(w==child)done=true;else if(w<0){done=true;st=-1;}}if(done&&eof)break;if(n<=0)std::this_thread::sleep_for(std::chrono::milliseconds(20));}close(p[0]);if(!done){kill(child,SIGKILL);waitpid(child,&st,0);}if(cancel)return {"cancelled",{}};if(!done||!eof||out.size()>1024*1024)return {"partial",{}};if(st>=0&&WIFEXITED(st)&&WEXITSTATUS(st)==0)return {"complete",out};if(out.find("Operation not permitted")!=std::string::npos||out.find("Permission denied")!=std::string::npos)return {"permission_denied",{}};return {"unavailable",{}};}
#endif
Inventory capture(std::atomic<bool>&cancel){
#ifdef _WIN32
 return windows_inventory(cancel);
#elif defined(__linux__)
 Inventory inv{"pulse-compatible",true,{},{}};std::string bin;for(auto p:{"/usr/bin/pactl","/bin/pactl"})if(access(p,X_OK)==0){bin=p;break;}if(bin.empty()){inv.complete=false;inv.warnings.push_back("backend_unavailable");return inv;}for(auto flow:{std::string("render"),std::string("capture")}){if(cancel)break;auto plural=flow=="render"?"sinks":"sources";auto singular=flow=="render"?"sink":"source";auto list=query({bin,"list",plural},6,cancel);if(list.status!="complete"){inv.complete=false;inv.warnings.push_back(flow+"_query_failed");continue;}auto d=query({bin,"get-default-"+std::string(singular)},6,cancel);std::string def;if(d.status=="complete")def=trim(d.data);else if(!cancel){auto info=query({bin,"info"},6,cancel);if(info.status=="complete"){std::istringstream f(info.data);std::string line,key=flow=="render"?"Default Sink:":"Default Source:";while(std::getline(f,line))if(line.rfind(key,0)==0){def=trim(line.substr(key.size()));break;}}}if(def=="n/a"||def=="none"||def=="(none)")def.clear();bool ok=true;auto v=parse_pulse(list.data,flow,def,ok);if(!ok){inv.complete=false;inv.warnings.push_back(flow+"_partial_or_default_unknown");}inv.endpoints.insert(inv.endpoints.end(),v.begin(),v.end());}if(cancel){inv.complete=false;inv.warnings.push_back("cancelled");}return inv;
#else
 return {"unsupported",false,{},{"backend_unavailable"}};
#endif
}
std::string json(const Diagnosis&d,bool reveal=false){std::ostringstream o;o<<"{\"schema\":2,\"backend\":"<<esc(d.inv.backend)<<",\"complete\":"<<(d.inv.complete?"true":"false")<<",\"warnings\":[";bool comma=false;for(auto&s:d.inv.warnings){if(comma)o<<',';comma=true;o<<esc(s);}o<<"],\"endpoints\":[";comma=false;int render=0,cap=0;for(auto&e:d.inv.endpoints){if(comma)o<<',';comma=true;o<<"{\"device\":"<<esc(e.flow+"-"+std::to_string(e.flow=="render"?++render:++cap))<<",\"direction\":"<<esc(e.flow)<<",\"state\":"<<esc(e.state)<<",\"virtual_hint\":"<<(e.virt?"true":"false")<<",\"monitor\":"<<(e.monitor?"true":"false")<<",\"default_roles\":[";bool c=false;for(auto&r:e.roles){if(c)o<<',';c=true;o<<esc(r);}o<<']';if(reveal)o<<",\"label\":"<<esc(e.name);o<<'}';}o<<"],\"findings\":[";comma=false;for(auto&f:d.findings){if(comma)o<<',';comma=true;o<<esc(f);}o<<"],\"note\":\"Metadata only, not app-specific routing, audibility or microphone signal.\"}";return o.str();}
std::string plain(const Diagnosis&d,bool reveal){std::ostringstream o;o<<d.inv.backend<<" | "<<(d.inv.complete?"complete inventory":"incomplete/unknown inventory")<<"\n";int r=0,c=0;for(auto&e:d.inv.endpoints){o<<e.flow<<'-'<<(e.flow=="render"?++r:++c);if(reveal)o<<" "<<e.name;o<<" | "<<e.state;if(e.virt)o<<" | virtual label hint";if(e.monitor)o<<" | monitor input";if(!e.roles.empty()){o<<" | defaults:";for(auto&role:e.roles)o<<' '<<role;}o<<'\n';}for(auto&f:d.findings)o<<"- "<<f<<'\n';o<<"Virtual cable hint: check source app output and receiving app input. Device names do not prove routing.\nSuspended endpoints can be normal; no microphone/audio stream read.\n";return o.str();}
void le16(std::vector<unsigned char>&b,uint16_t v){b.push_back(v&255);b.push_back(v>>8);}
void le32(std::vector<unsigned char>&b,uint32_t v){for(int i=0;i<4;++i)b.push_back((v>>(8*i))&255);}
void text(std::vector<unsigned char>&b,const char*s){for(int i=0;i<4;++i)b.push_back(s[i]);}
std::vector<unsigned char> tone(){constexpr int rate=16000,n=10400,fade=800;std::vector<unsigned char>b;b.reserve(44+n*2);text(b,"RIFF");le32(b,36+n*2);text(b,"WAVE");text(b,"fmt ");le32(b,16);le16(b,1);le16(b,1);le32(b,rate);le32(b,rate*2);le16(b,2);le16(b,16);text(b,"data");le32(b,n*2);for(int i=0;i<n;++i){double env=std::min({1.0,double(i)/fade,double(n-1-i)/fade});auto v=int16_t(std::lround(32767*0.05*env*std::sin(2*3.14159265358979323846*440*i/rate)));le16(b,static_cast<uint16_t>(v));}return b;}
bool playback(std::atomic<bool>&cancel){auto b=tone();if(cancel)return false;
#ifdef _WIN32
 return PlaySoundW(reinterpret_cast<LPCWSTR>(b.data()),nullptr,SND_MEMORY|SND_SYNC|SND_NODEFAULT)!=FALSE;
#elif defined(__linux__)
 std::string bin;for(auto p:{"/usr/bin/paplay","/bin/paplay"})if(access(p,X_OK)==0){bin=p;break;}if(bin.empty())return false;FILE*f=tmpfile();if(!f)return false;if(fwrite(b.data(),1,b.size(),f)!=b.size()){fclose(f);return false;}fflush(f);rewind(f);int fd=fileno(f);pid_t child=fork();if(child==0){dup2(fd,STDIN_FILENO);int null=open("/dev/null",O_WRONLY);if(null>=0){dup2(null,STDOUT_FILENO);dup2(null,STDERR_FILENO);if(null>2)close(null);}execl(bin.c_str(),bin.c_str(),(char*)nullptr);_exit(127);}fclose(f);if(child<0)return false;auto end=Clock::now()+std::chrono::seconds(5);int st=0;while(!cancel&&Clock::now()<end){auto w=waitpid(child,&st,WNOHANG);if(w==child)return WIFEXITED(st)&&WEXITSTATUS(st)==0;if(w<0)return false;std::this_thread::sleep_for(std::chrono::milliseconds(25));}kill(child,SIGKILL);waitpid(child,&st,0);return false;
#else
 return false;
#endif
}
bool export_new(const fs::path&p,const std::string&s){
#ifdef _WIN32
 HANDLE h=CreateFileW(p.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);if(h==INVALID_HANDLE_VALUE)return false;DWORD n=0;BOOL ok=WriteFile(h,s.data(),DWORD(s.size()),&n,nullptr);CloseHandle(h);return ok&&n==s.size();
#else
 int fd=open(p.c_str(),O_WRONLY|O_CREAT|O_EXCL,0600);if(fd<0)return false;size_t n=0;while(n<s.size()){auto w=write(fd,s.data()+n,s.size()-n);if(w<=0){close(fd);return false;}n+=size_t(w);}return close(fd)==0;
#endif
}
#ifdef _WIN32
HWND gscan,gstop,gtone,gsave,gcopy,gshow,gout;std::atomic<bool>gcancel{false};std::thread gworker;Diagnosis gcurrent;bool gactive=false,ghave=false,gtonejob=false;
void show(std::string s){std::string t;for(char c:s){if(c=='\n')t+='\r';t+=c;}auto w=wide(t);SetWindowTextW(gout,w.c_str());}
void enabled(bool on){gactive=on;EnableWindow(gscan,!on);EnableWindow(gtone,!on);EnableWindow(gstop,on&&!gtonejob);EnableWindow(gsave,!on&&ghave);EnableWindow(gcopy,!on&&ghave);EnableWindow(gshow,!on);}
void render(){if(ghave)show(plain(gcurrent,SendMessageW(gshow,BM_GETCHECK,0,0)==BST_CHECKED));}
void scan(HWND w){if(gactive)return;gcancel=false;gtonejob=false;enabled(true);show("Reading audio endpoint metadata, not audio streams...");gworker=std::thread([w]{try{gcurrent=analyze(capture(gcancel));PostMessageW(w,WM_APP+1,0,0);}catch(...){PostMessageW(w,WM_APP+1,1,0);}});}
void test(HWND w){if(gactive)return;if(MessageBoxW(w,L"Play a gentle 440 Hz tone for 0.65 seconds on the configured output? Lower hardware volume first if needed. No microphone is opened.",L"AudioDoctor",MB_YESNO|MB_ICONQUESTION)!=IDYES)return;gcancel=false;gtonejob=true;enabled(true);gworker=std::thread([w]{bool ok=false;try{ok=playback(gcancel);}catch(...){}PostMessageW(w,WM_APP+2,ok?1:0,0);});}
void save(HWND w){wchar_t path[32768]{};OPENFILENAMEW f{};f.lStructSize=sizeof f;f.hwndOwner=w;f.lpstrFilter=L"Redacted JSON\0*.json\0\0";f.lpstrFile=path;f.nMaxFile=32768;f.lpstrDefExt=L"json";f.Flags=OFN_OVERWRITEPROMPT|OFN_NOCHANGEDIR;if(GetSaveFileNameW(&f)&&!export_new(path,json(gcurrent,false)))MessageBoxW(w,L"Cannot create new file; no overwrite.",L"AudioDoctor",MB_OK|MB_ICONERROR);}
void copy(HWND owner){auto text=wide(plain(gcurrent,false));if(!OpenClipboard(owner))return;if(EmptyClipboard()){auto h=GlobalAlloc(GMEM_MOVEABLE,(text.size()+1)*sizeof(wchar_t));if(h){auto p=GlobalLock(h);if(p){std::memcpy(p,text.c_str(),(text.size()+1)*sizeof(wchar_t));GlobalUnlock(h);if(!SetClipboardData(CF_UNICODETEXT,h))GlobalFree(h);}else GlobalFree(h);}}CloseClipboard();}
LRESULT CALLBACK wnd(HWND w,UINT m,WPARAM wp,LPARAM lp){switch(m){case WM_CREATE:{auto mk=[&](const wchar_t*c,const wchar_t*t,DWORD st,int x,int y,int width,int h,int id=0){auto hnd=CreateWindowExW(0,c,t,WS_CHILD|WS_VISIBLE|st,x,y,width,h,w,(HMENU)(INT_PTR)id,GetModuleHandleW(nullptr),nullptr);SendMessageW(hnd,WM_SETFONT,(WPARAM)GetStockObject(DEFAULT_GUI_FONT),TRUE);return hnd;};mk(L"STATIC",L"AUDIODOCTOR 0.2 | Read-only audio endpoint diagnosis",0,16,12,800,25);gscan=mk(L"BUTTON",L"Scan endpoints",0,16,45,135,28,10);gstop=mk(L"BUTTON",L"Cancel",0,160,45,80,28,11);gtone=mk(L"BUTTON",L"Test output",0,250,45,110,28,12);gsave=mk(L"BUTTON",L"Save JSON",0,370,45,110,28,13);gcopy=mk(L"BUTTON",L"Copy redacted",0,490,45,125,28,14);gshow=mk(L"BUTTON",L"Local labels",BS_AUTOCHECKBOX,625,45,125,28,15);SendMessageW(gshow,BM_SETCHECK,BST_CHECKED,0);gout=mk(L"EDIT",L"No automatic inventory or sound. Microphone recording never occurs.",WS_BORDER|ES_MULTILINE|ES_READONLY|WS_VSCROLL|WS_HSCROLL,16,90,790,450,16);enabled(false);return 0;}
 case WM_SIZE:if(gout)MoveWindow(gout,16,90,std::max(100,int(LOWORD(lp))-32),std::max(100,int(HIWORD(lp))-106),TRUE);return 0;case WM_COMMAND:switch(LOWORD(wp)){case 10:scan(w);break;case 11:gcancel=true;break;case 12:test(w);break;case 13:if(ghave&&!gactive)save(w);break;case 14:if(ghave&&!gactive)copy(w);break;case 15:if(!gactive)render();break;}return 0;
 case WM_APP+1:if(gworker.joinable())gworker.join();ghave=!wp;enabled(false);if(wp)show("Inventory failed.");else render();return 0;
 case WM_APP+2:if(gworker.joinable())gworker.join();gtonejob=false;enabled(false);if(wp){int answer=MessageBoxW(w,L"Playback API returned success. Did you actually hear the tone?",L"AudioDoctor",MB_YESNO|MB_ICONQUESTION);MessageBoxW(w,answer==IDYES?L"You heard this output test. Other app routing is still unknown.":L"Audibility was not confirmed. Check the configured output route and hardware volume.",L"AudioDoctor",MB_OK);}else MessageBoxW(w,L"Playback unsuccessful or unavailable. No settings were changed.",L"AudioDoctor",MB_OK|MB_ICONWARNING);return 0;
 case WM_CLOSE:gcancel=true;if(gworker.joinable())gworker.join();DestroyWindow(w);return 0;case WM_DESTROY:PostQuitMessage(0);return 0;}return DefWindowProcW(w,m,wp,lp);}
int gui(){WNDCLASSW c{};c.lpfnWndProc=wnd;c.hInstance=GetModuleHandleW(nullptr);c.lpszClassName=L"AudioDoctorNative";c.hCursor=LoadCursorW(nullptr,IDC_ARROW);c.hbrBackground=(HBRUSH)(COLOR_WINDOW+1);if(!RegisterClassW(&c))return 2;HWND w=CreateWindowW(c.lpszClassName,L"AudioDoctor 0.2",WS_OVERLAPPEDWINDOW,CW_USEDEFAULT,CW_USEDEFAULT,880,620,nullptr,nullptr,c.hInstance,nullptr);if(!w)return 2;ShowWindow(w,SW_SHOW);MSG msg;while(GetMessageW(&msg,nullptr,0,0)>0){TranslateMessage(&msg);DispatchMessageW(&msg);}return 0;}
#else
int gui(){std::cerr<<"Native GUI currently Windows only; use CLI.\n";return 2;}
#endif
std::atomic<bool> cli_stop{false};
#ifdef _WIN32
BOOL WINAPI stop_signal(DWORD type){if(type==CTRL_C_EVENT||type==CTRL_BREAK_EVENT){cli_stop=true;return TRUE;}return FALSE;}
#else
void stop_signal(int){cli_stop=true;}
#endif
void check(bool v,const char*m){if(!v)throw std::runtime_error(m);}
void selftest(){bool ok=true;auto render=parse_pulse("Sink #1\n State: SUSPENDED\n Name: private-output\n Description: Virtual Cable\n", "render","private-output",ok);check(ok&&render.size()==1&&render[0].state=="suspended"&&render[0].virt&&render[0].roles.size()==1,"Pulse render");auto capture=parse_pulse("Source #2\n State: IDLE\n Name: private-output.monitor\n Description: Monitor of output\n Monitor of Sink: 1\n","capture","private-output.monitor",ok);check(ok&&capture[0].monitor,"monitor");Inventory i{"pulse-compatible",true,{render[0],capture[0]},{}};auto d=analyze(i);check(std::find(d.findings.begin(),d.findings.end(),"render_default_virtual")!=d.findings.end(),"virtual default");check(std::find(d.findings.begin(),d.findings.end(),"capture_default_monitor")!=d.findings.end(),"monitor default");check(std::find(d.findings.begin(),d.findings.end(),"no_render_available")==d.findings.end(),"suspended normal");check(json(d).find("private-output")==std::string::npos&&json(d).find("Virtual Cable")==std::string::npos,"redact");check(json(d,true).find("Virtual Cable")!=std::string::npos&&json(d,true).find("private-output")==std::string::npos,"explicit names no IDs");auto partial=analyze({"unsupported",false,{},{"backend_unavailable"}});check(std::find(partial.findings.begin(),partial.findings.end(),"render_availability_unknown")!=partial.findings.end(),"unknown not absent");Endpoint a{"a","A","render","active",{"multimedia"},false,false},b{"b","B","render","active",{"communications"},false,false};auto roles=analyze({"windows-mmdevice",true,{a,b},{}});check(std::find(roles.findings.begin(),roles.findings.end(),"render_communication_default_differs")!=roles.findings.end(),"roles");ok=true;parse_pulse("Sink #1\n Name: endpoint\n","render","different",ok);check(!ok,"missing default");auto wav=tone();check(wav.size()==20844&&std::string(wav.begin(),wav.begin()+4)=="RIFF"&&std::string(wav.begin()+8,wav.begin()+12)=="WAVE","WAV size/header");int peak=0;for(size_t n=44;n+1<wav.size();n+=2){auto v=int16_t(uint16_t(wav[n])|(uint16_t(wav[n+1])<<8));peak=std::max(peak,std::abs(int(v)));}check(peak<=1639&&peak>1500,"gentle amplitude");check(wav[44]==0&&wav[45]==0&&wav[wav.size()-2]==0&&wav.back()==0,"fade");std::atomic<bool>cancel{true};check(!playback(cancel),"cancel before output");std::cout<<"Self-test passed (14 assertions; no playback)\n";}
int run(std::vector<std::string>a){try{if(a.size()&&a[0]=="--help"){std::cout<<"audiodoctor [--json --show-device-names --output FILE] | --tone | --gui | --self-test\n";return 0;}if(a.size()&&(a[0]=="gui"||a[0]=="--gui"))return gui();if(a.size()&&a[0]=="--self-test"){selftest();return 0;}
#if defined(_WIN32) && defined(DESKTOP_ENTRY)
 if(a.empty())return gui();
#endif
#ifdef _WIN32
 SetConsoleCtrlHandler(stop_signal,TRUE);
#else
 signal(SIGINT,stop_signal);
#endif
 if(a.size()==1&&a[0]=="--tone"){std::cout<<"Testing configured default output (no recording). Playback success does not prove audibility.\n";return playback(cli_stop)?0:1;}bool j=false,reveal=false;std::string path;for(size_t i=0;i<a.size();++i){if(a[i]=="--json")j=true;else if(a[i]=="--show-device-names")reveal=true;else if(i+1<a.size()&&a[i]=="--output")path=a[++i];else throw std::runtime_error("unknown option");}auto d=analyze(capture(cli_stop));if(path.empty())std::cout<<(j?json(d,reveal):plain(d,reveal))<<'\n';else if(!export_new(fs::u8path(path),json(d,false)))throw std::runtime_error("cannot create new output");if(cli_stop)return 130;return d.inv.complete?0:1;}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 2;}}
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
