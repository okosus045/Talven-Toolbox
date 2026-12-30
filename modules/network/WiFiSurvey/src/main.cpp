#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <map>
#include <optional>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>
#ifdef _WIN32
#include <windows.h>
#include <wlanapi.h>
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
struct Adapter {std::string id,name,state="unknown",ssid,bssid,ssid_key,band,quality_state="unknown";Num rssi,percent,frequency,channel,rx,tx;};
struct Sample {std::string backend,status,utc;double seconds=0;std::vector<Adapter> adapters;};
struct Session {std::vector<Sample> samples;};
std::string utc(){std::time_t t=std::time(nullptr);std::tm tm{};
#ifdef _WIN32
 gmtime_s(&tm,&t);
#else
 gmtime_r(&t,&tm);
#endif
 char b[32];std::strftime(b,sizeof b,"%Y-%m-%dT%H:%M:%SZ",&tm);return b;}
std::string trim(std::string s){auto a=s.find_first_not_of(" \t\r\n");if(a==std::string::npos)return {};return s.substr(a,s.find_last_not_of(" \t\r\n")-a+1);}
std::string clean(std::string s,size_t cap=240){std::string out;for(size_t i=0;i<s.size()&&out.size()<cap;){unsigned char b=s[i];if(b<128){out+=(b<32||b==127)?'?':char(b);++i;continue;}int n=b>=0xc2&&b<=0xdf?2:b>=0xe0&&b<=0xef?3:b>=0xf0&&b<=0xf4?4:0;bool ok=n&&i+size_t(n)<=s.size();if(ok){for(int j=1;j<n;++j)if((static_cast<unsigned char>(s[i+j])&0xc0)!=0x80)ok=false;unsigned char a=s[i+1];if((b==0xe0&&a<0xa0)||(b==0xed&&a>=0xa0)||(b==0xf0&&a<0x90)||(b==0xf4&&a>=0x90))ok=false;}if(!ok){char x[5];std::snprintf(x,sizeof x,"\\x%02x",b);if(out.size()+4>cap)break;out+=x;++i;}else{if(out.size()+size_t(n)>cap)break;out+=s.substr(i,n);i+=n;}}return out;}
std::string esc(const std::string&s){std::string r="\"";for(unsigned char c:s){if(c=='"'||c=='\\'){r+='\\';r+=char(c);}else if(c<32||c==127){char b[7];std::snprintf(b,sizeof b,"\\u%04x",c);r+=b;}else r+=char(c);}return r+'"';}
std::string num(Num v){if(!v)return "null";std::ostringstream o;o<<std::setprecision(12)<<*v;return o.str();}
std::string shown(Num v,const char*unit){if(!v)return "Unknown";std::ostringstream o;o<<std::setprecision(6)<<*v<<' '<<unit;return o.str();}
Num numeric(const std::string&s,double lo,double hi){try{size_t n=0;double v=std::stod(trim(s),&n);if(n==trim(s).size()&&std::isfinite(v)&&v>=lo&&v<=hi)return v;}catch(...){}return {};}
void frequency(Adapter&a,int f){if(f<2300||f>8000)return;a.frequency=f;if(f==2484){a.band="2.4 GHz";a.channel=14;}else if(f>=2412&&f<=2472&&(f-2407)%5==0){a.band="2.4 GHz";a.channel=(f-2407)/5;}else if(f>=5005&&f<=5895&&(f-5000)%5==0){a.band="5 GHz";a.channel=(f-5000)/5;}else if(f==5935){a.band="6 GHz";a.channel=2;}else if(f>=5955&&f<=7115&&(f-5950)%5==0){a.band="6 GHz";a.channel=(f-5950)/5;}}
bool ifname(const std::string&s){return !s.empty()&&s.size()<=64&&s[0]!='-'&&s.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.:-")==std::string::npos;}
std::vector<Adapter> parse_iw_dev(const std::string&raw,bool*limited=nullptr){std::vector<Adapter> out;std::istringstream f(raw);std::string line,name;while(std::getline(f,line)){auto t=trim(line);if(t.rfind("Interface ",0)==0)name=trim(t.substr(10));else if(t.rfind("type ",0)==0){if(trim(t.substr(5))=="managed"&&ifname(name)){if(out.size()>=16){if(limited)*limited=true;}else if(std::none_of(out.begin(),out.end(),[&](auto&x){return x.id==name;})){Adapter a;a.id=name;a.name=name;out.push_back(a);}}name.clear();}}return out;}
bool mac(const std::string&s){if(s.size()!=17)return false;for(size_t i=0;i<s.size();++i){if((i+1)%3==0){if(s[i]!=':')return false;}else if(std::string("0123456789abcdefABCDEF").find(s[i])==std::string::npos)return false;}return true;}
Num first_number(const std::string&s,const std::string&unit,double lo,double hi){std::istringstream in(s);std::string n,u;if(!(in>>n>>u)||u!=unit)return {};return numeric(n,lo,hi);}
void parse_link(Adapter&a,const std::string&raw){std::istringstream f(raw);std::string line;while(std::getline(f,line)){auto t=trim(line);if(t=="Not connected."){a.state="disconnected";a.quality_state="status_only";return;}if(t.rfind("Connected to ",0)==0){std::istringstream s(t.substr(13));std::string b;s>>b;if(mac(b)){a.state="connected";a.bssid=b;a.quality_state="observed";}}
 else if(t.rfind("SSID:",0)==0){a.ssid_key=t.substr(5);if(a.ssid_key.size()&&a.ssid_key[0]==' ')a.ssid_key.erase(0,1);a.ssid=clean(a.ssid_key,128);}else if(t.rfind("freq:",0)==0){auto v=numeric(trim(t.substr(5)),2300,8000);if(v&&std::floor(*v)==*v)frequency(a,int(*v));}
 else if(t.rfind("signal:",0)==0)a.rssi=first_number(t.substr(7),"dBm",-150,0);else if(t.rfind("rx bitrate:",0)==0)a.rx=first_number(t.substr(11),"MBit/s",0,1000000);else if(t.rfind("tx bitrate:",0)==0)a.tx=first_number(t.substr(11),"MBit/s",0,1000000);}
 if(a.state!="connected"){a.ssid.clear();a.ssid_key.clear();a.bssid.clear();a.band.clear();a.rssi.reset();a.frequency.reset();a.channel.reset();a.rx.reset();a.tx.reset();a.quality_state="unknown";}}
#ifdef _WIN32
std::string utf8(const wchar_t*s){int n=WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,s,-1,nullptr,0,nullptr,nullptr);if(n<=0)return {};std::string r(n,'\0');WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,s,-1,r.data(),n,nullptr,nullptr);r.pop_back();return r;}
std::wstring wide(const std::string&s){int n=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s.c_str(),-1,nullptr,0);if(n<=0)return {};std::wstring r(n,L'\0');MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s.c_str(),-1,r.data(),n);r.pop_back();return r;}
std::string hexid(const void*p,size_t n){auto*a=static_cast<const unsigned char*>(p);std::string s;for(size_t i=0;i<n;++i){char b[3];std::snprintf(b,sizeof b,"%02x",a[i]);s+=b;}return s;}
std::string wifi_state(WLAN_INTERFACE_STATE s){switch(s){case wlan_interface_state_connected:return "connected";case wlan_interface_state_disconnected:return "disconnected";case wlan_interface_state_associating:return "associating";case wlan_interface_state_authenticating:return "authenticating";case wlan_interface_state_disconnecting:return "disconnecting";case wlan_interface_state_not_ready:return "not_ready";default:return "unknown";}}
#endif
#ifdef __linux__
struct Query {std::string status,data;};
Query query(const std::vector<std::string>&args,int sec,std::atomic<bool>&cancel){if(cancel)return {"cancelled",{}};int p[2];if(pipe(p)<0)return {"unavailable",{}};std::vector<char*>av;for(auto&s:args)av.push_back(const_cast<char*>(s.c_str()));av.push_back(nullptr);pid_t child=fork();if(child==0){int null=open("/dev/null",O_RDONLY);if(null>=0){dup2(null,STDIN_FILENO);if(null>2)close(null);}close(p[0]);dup2(p[1],STDOUT_FILENO);dup2(p[1],STDERR_FILENO);if(p[1]>2)close(p[1]);execv(av[0],av.data());_exit(127);}close(p[1]);if(child<0){close(p[0]);return {"unavailable",{}};}fcntl(p[0],F_SETFL,fcntl(p[0],F_GETFL)|O_NONBLOCK);auto end=Clock::now()+std::chrono::seconds(sec);std::string out;bool done=false,eof=false;int st=0;while(!cancel&&Clock::now()<end){char b[8192];auto n=read(p[0],b,sizeof b);if(n>0){out.append(b,size_t(n));if(out.size()>1024*1024)break;}else if(n==0)eof=true;if(!done){auto w=waitpid(child,&st,WNOHANG);if(w==child)done=true;else if(w<0){done=true;st=-1;}}if(done&&eof)break;if(n<=0)std::this_thread::sleep_for(std::chrono::milliseconds(20));}close(p[0]);if(!done){kill(child,SIGKILL);waitpid(child,&st,0);}if(cancel)return {"cancelled",{}};if(!done||!eof||out.size()>1024*1024)return {"partial",{}};if(st>=0&&WIFEXITED(st)&&WEXITSTATUS(st)==0)return {"complete",out};if(out.find("Operation not permitted")!=std::string::npos||out.find("Permission denied")!=std::string::npos)return {"permission_denied",{}};return {"unavailable",{}};}
std::string iw_path(){for(auto p:{"/usr/sbin/iw","/sbin/iw","/usr/bin/iw","/bin/iw"})if(access(p,X_OK)==0)return p;return {};}
#endif
Sample capture(std::atomic<bool>&cancel){Sample s{"unsupported","unavailable",utc(),0,{}};
#ifdef _WIN32
 s.backend="windows-wlan";DWORD version=0;HANDLE h=nullptr;DWORD code=WlanOpenHandle(2,nullptr,&version,&h);if(code!=ERROR_SUCCESS){s.status=code==ERROR_ACCESS_DENIED?"permission_denied":"unavailable";return s;}struct Guard{HANDLE h;~Guard(){WlanCloseHandle(h,nullptr);}}g{h};PWLAN_INTERFACE_INFO_LIST list=nullptr;code=WlanEnumInterfaces(h,nullptr,&list);if(code!=ERROR_SUCCESS){s.status=code==ERROR_ACCESS_DENIED?"permission_denied":"unavailable";return s;}s.status="complete";for(DWORD i=0;i<list->dwNumberOfItems&&i<16&&!cancel;++i){auto&row=list->InterfaceInfo[i];Adapter a;a.id=hexid(&row.InterfaceGuid,sizeof row.InterfaceGuid);a.name=clean(utf8(row.strInterfaceDescription));a.state=wifi_state(row.isState);a.quality_state="status_only";if(row.isState==wlan_interface_state_connected){DWORD size=0;PVOID data=nullptr;WLAN_OPCODE_VALUE_TYPE type{};auto e=WlanQueryInterface(h,&row.InterfaceGuid,wlan_intf_opcode_current_connection,nullptr,&size,&data,&type);if(e==ERROR_SUCCESS&&data&&size>=sizeof(WLAN_CONNECTION_ATTRIBUTES)){auto*c=static_cast<WLAN_CONNECTION_ATTRIBUTES*>(data);auto&v=c->wlanAssociationAttributes;a.state=wifi_state(c->isState);if(c->isState==wlan_interface_state_connected){size_t n=std::min<size_t>(v.dot11Ssid.uSSIDLength,sizeof v.dot11Ssid.ucSSID);a.ssid_key=std::string(reinterpret_cast<const char*>(v.dot11Ssid.ucSSID),n);a.ssid=clean(a.ssid_key,128);a.bssid=hexid(v.dot11Bssid,6);if(v.wlanSignalQuality<=100)a.percent=v.wlanSignalQuality;if(v.ulRxRate)a.rx=double(v.ulRxRate)/1000;if(v.ulTxRate)a.tx=double(v.ulTxRate)/1000;a.quality_state="observed";}}else{a.quality_state=e==ERROR_ACCESS_DENIED?"permission_denied":"unavailable";s.status="partial";}if(data)WlanFreeMemory(data);size=0;data=nullptr;e=WlanQueryInterface(h,&row.InterfaceGuid,wlan_intf_opcode_channel_number,nullptr,&size,&data,&type);if(e==ERROR_SUCCESS&&data&&size>=sizeof(ULONG)){ULONG ch=*static_cast<ULONG*>(data);if(ch>0&&ch<=233)a.channel=ch;}else if(e==ERROR_ACCESS_DENIED){s.status="partial";}if(data)WlanFreeMemory(data);}
 s.adapters.push_back(std::move(a));}if(list->dwNumberOfItems>16)s.status="partial";WlanFreeMemory(list);
#elif defined(__linux__)
 auto path=iw_path();if(!path.empty()){s.backend="linux-iw";auto q=query({path,"dev"},4,cancel);if(q.status=="complete"){s.status="complete";bool limited=false;s.adapters=parse_iw_dev(q.data,&limited);if(limited)s.status="partial";for(auto&a:s.adapters){if(cancel)break;auto l=query({path,"dev",a.id,"link"},3,cancel);if(l.status=="complete"){parse_link(a,l.data);if(a.state=="unknown")s.status="partial";}else{a.quality_state=l.status;s.status="partial";}}}else s.status=q.status;}
 if(s.backend!="linux-iw"||s.status=="unavailable"||s.status=="permission_denied"){std::ifstream f("/proc/net/wireless");if(f){std::string line;std::getline(f,line);std::getline(f,line);s.backend="linux-proc-wireless";s.status="partial";while(s.adapters.size()<16&&std::getline(f,line)){auto pos=line.find(':');if(pos==std::string::npos)continue;auto name=trim(line.substr(0,pos));if(!ifname(name))continue;Adapter a;a.id=name;a.name=name;a.quality_state="status_only_no_units";s.adapters.push_back(a);} }else if(s.backend=="unsupported")s.backend="linux-iw";}
#endif
 if(cancel)s.status="cancelled";return s;}
struct Change{size_t sample;std::string id,kind;};
std::vector<Change> changes(const Session&s){std::vector<Change>out;for(size_t i=1;i<s.samples.size()&&out.size()<240;++i){auto&old=s.samples[i-1];auto&now=s.samples[i];for(auto&a:now.adapters){auto p=std::find_if(old.adapters.begin(),old.adapters.end(),[&](auto&x){return x.id==a.id;});if(p==old.adapters.end())continue;auto add=[&](std::string kind){if(out.size()<240)out.push_back({i,a.id,std::move(kind)});};auto diff=[&](Num x,Num y,double threshold){return x&&y&&std::abs(*x-*y)>=threshold;};auto rate=[&](Num x,Num y){return x&&y&&std::abs(*x-*y)>=std::max(1.0,0.3*std::abs(*x));};if(p->state!="unknown"&&a.state!="unknown"&&p->state!=a.state)add("state_changed");if(p->channel&&a.channel&&*p->channel!=*a.channel)add("channel_changed");if(p->frequency&&a.frequency&&*p->frequency!=*a.frequency)add("frequency_changed");if(!p->band.empty()&&!a.band.empty()&&p->band!=a.band)add("band_changed");if(!p->ssid_key.empty()&&!a.ssid_key.empty()&&p->ssid_key!=a.ssid_key)add("ssid_changed");if(!p->bssid.empty()&&!a.bssid.empty()&&p->bssid!=a.bssid)add("bssid_changed");if(diff(p->rssi,a.rssi,5))add("rssi_changed");if(diff(p->percent,a.percent,10))add("signal_percent_changed");if(rate(p->rx,a.rx))add("rx_rate_changed");if(rate(p->tx,a.tx))add("tx_rate_changed");}}return out;}
struct Labels{std::map<std::string,std::string>v;std::string get(const std::string&k){auto it=v.find(k);if(it!=v.end())return it->second;auto name="adapter-"+std::to_string(v.size()+1);v[k]=name;return name;}};
std::string json(const Session&s){Labels l;std::ostringstream o;o<<std::setprecision(12)<<"{\"schema\":2,\"samples\":[";bool comma=false;for(auto&x:s.samples){if(comma)o<<',';comma=true;o<<"{\"backend\":"<<esc(x.backend)<<",\"status\":"<<esc(x.status)<<",\"captured_utc\":"<<esc(x.utc)<<",\"elapsed_seconds\":"<<x.seconds<<",\"adapters\":[";bool c=false;for(auto&a:x.adapters){if(c)o<<',';c=true;o<<"{\"adapter\":"<<esc(l.get(a.id))<<",\"state\":"<<esc(a.state)<<",\"quality_state\":"<<esc(a.quality_state)<<",\"rssi_dbm\":"<<num(a.rssi)<<",\"signal_percent\":"<<num(a.percent)<<",\"frequency_mhz\":"<<num(a.frequency)<<",\"channel\":"<<num(a.channel)<<",\"band\":"<<esc(a.band)<<",\"rx_mbps\":"<<num(a.rx)<<",\"tx_mbps\":"<<num(a.tx)<<'}';}o<<"]}";}o<<"],\"changes\":[";comma=false;auto ch=changes(s);for(auto&x:ch){if(comma)o<<',';comma=true;o<<"{\"sample\":"<<x.sample<<",\"adapter\":"<<esc(l.get(x.id))<<",\"kind\":"<<esc(x.kind)<<'}';}o<<"],\"change_limit\":240,\"note\":\"Link status only; no internet connectivity, throughput or congestion proof. Missing metrics are not zero.\"}";return o.str();}
std::string plain(const Session&s,bool reveal){if(s.samples.empty())return "No completed samples.\n";Labels l;for(auto&x:s.samples)for(auto&a:x.adapters)l.get(a.id);auto&x=s.samples.back();std::ostringstream o;o<<x.backend<<" | "<<x.status<<" | "<<x.utc<<" | "<<s.samples.size()<<" samples\n";for(auto&a:x.adapters){o<<l.get(a.id)<<" "<<a.state<<" ["<<a.quality_state<<"]";if(reveal)o<<" | "<<a.name<<" | SSID "<<a.ssid<<" | BSSID "<<a.bssid;o<<"\n  RSSI "<<shown(a.rssi,"dBm")<<" | signal "<<shown(a.percent,"%")<<" | channel "<<shown(a.channel,"")<<" | freq "<<shown(a.frequency,"MHz")<<" "<<a.band<<"\n  RX "<<shown(a.rx,"Mb/s")<<" TX "<<shown(a.tx,"Mb/s");if((a.rssi&&*a.rssi<=-75)||(a.percent&&*a.percent<=35))o<<" | low reported signal; investigate, not proof of cause";o<<'\n';}auto ch=changes(s);o<<ch.size()<<" retained observed changes (limit 240)\n";for(size_t i=ch.size()>20?ch.size()-20:0;i<ch.size();++i)o<<"  sample "<<ch[i].sample+1<<' '<<l.get(ch[i].id)<<' '<<ch[i].kind<<'\n';o<<"Link status not internet connectivity or measured throughput.\n";return o.str();}
bool export_new(const fs::path&p,const std::string&s){
#ifdef _WIN32
 HANDLE h=CreateFileW(p.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);if(h==INVALID_HANDLE_VALUE)return false;DWORD n=0;BOOL ok=WriteFile(h,s.data(),DWORD(s.size()),&n,nullptr);CloseHandle(h);return ok&&n==s.size();
#else
 int fd=open(p.c_str(),O_WRONLY|O_CREAT|O_EXCL,0600);if(fd<0)return false;size_t n=0;while(n<s.size()){auto w=write(fd,s.data()+n,s.size()-n);if(w<=0){close(fd);return false;}n+=size_t(w);}return close(fd)==0;
#endif
}
void validate(int n,double delay){if(n<1||n>240||!std::isfinite(delay)||delay<5||delay>3600)throw std::runtime_error("samples 1..240, interval 5..3600");}
#ifdef _WIN32
HWND gcount,gdelay,gonce,gstart,gstop,gsave,gcopy,gshow,gout,gchart,gselect,gmetric;std::atomic<bool>gcancel{false};std::thread gworker;Session gsession;bool gactive=false;std::vector<std::string>gids;
std::wstring getText(HWND h){int n=GetWindowTextLengthW(h);std::wstring s(n+1,L'\0');GetWindowTextW(h,s.data(),n+1);s.resize(n);return s;}
void show(std::string s){std::string t;for(char c:s){if(c=='\n')t+='\r';t+=c;}auto w=wide(t);SetWindowTextW(gout,w.c_str());}
void enabled(bool on){gactive=on;for(HWND h:{gcount,gdelay,gonce,gstart})EnableWindow(h,!on);EnableWindow(gstop,on);EnableWindow(gsave,!on&&!gsession.samples.empty());EnableWindow(gcopy,!on&&!gsession.samples.empty());}
void render(){show(plain(gsession,SendMessageW(gshow,BM_GETCHECK,0,0)==BST_CHECKED));Labels labels;for(auto&s:gsession.samples)for(auto&a:s.adapters){auto label=labels.get(a.id);if(std::find(gids.begin(),gids.end(),a.id)==gids.end()){gids.push_back(a.id);auto w=wide(label);SendMessageW(gselect,CB_ADDSTRING,0,(LPARAM)w.c_str());}}if(!gids.empty()&&SendMessageW(gselect,CB_GETCURSEL,0,0)==CB_ERR)SendMessageW(gselect,CB_SETCURSEL,0,0);InvalidateRect(gchart,nullptr,TRUE);}
void chart(HDC dc,RECT r){FillRect(dc,&r,(HBRUSH)(COLOR_WINDOW+1));SetBkMode(dc,TRANSPARENT);bool pct=SendMessageW(gmetric,CB_GETCURSEL,0,0)==1;auto title=pct?L"Signal % (reported, never converted)":L"RSSI dBm (reported, never converted)";TextOutW(dc,r.left+6,r.top+3,title,int(wcslen(title)));int idx=int(SendMessageW(gselect,CB_GETCURSEL,0,0));if(idx<0||idx>=int(gids.size())||gsession.samples.empty())return;int left=r.left+8,right=r.right-8,top=r.top+25,bottom=r.bottom-8;if(right<=left||bottom<=top)return;HPEN pen=CreatePen(PS_SOLID,2,RGB(35,112,190));auto old=SelectObject(dc,pen);bool have=false;for(size_t i=0;i<gsession.samples.size();++i){auto&s=gsession.samples[i];auto p=std::find_if(s.adapters.begin(),s.adapters.end(),[&](auto&a){return a.id==gids[idx];});Num v=p==s.adapters.end()?Num{}:pct?p->percent:p->rssi;if(!v){have=false;continue;}double scaled=pct?*v/100:(*v+150)/150;scaled=std::clamp(scaled,0.0,1.0);int x=left+int(double(right-left)*i/std::max<size_t>(1,gsession.samples.size()-1));int y=bottom-int((bottom-top)*scaled);if(have)LineTo(dc,x,y);else{MoveToEx(dc,x,y,nullptr);LineTo(dc,x+1,y);}have=true;}SelectObject(dc,old);DeleteObject(pen);}
void start(HWND w,bool once){if(gactive)return;try{int n=1;double delay=5;if(!once){size_t pos=0;auto x=getText(gcount);n=std::stoi(x,&pos);if(pos!=x.size())throw std::runtime_error("invalid");x=getText(gdelay);delay=std::stod(x,&pos);if(pos!=x.size())throw std::runtime_error("invalid");}validate(n,delay);gcancel=false;gsession.samples.clear();gids.clear();SendMessageW(gselect,CB_RESETCONTENT,0,0);enabled(true);show("Reading current Wi-Fi status only...");gworker=std::thread([w,n,delay]{try{auto start=Clock::now();for(int i=0;i<n&&!gcancel;++i){auto s=capture(gcancel);s.seconds=std::chrono::duration<double>(Clock::now()-start).count();if(!gcancel){auto*p=new Sample(std::move(s));if(!PostMessageW(w,WM_APP+1,0,(LPARAM)p))delete p;}if(i+1<n){auto end=Clock::now()+std::chrono::duration<double>(delay);while(!gcancel&&Clock::now()<end)std::this_thread::sleep_for(std::chrono::milliseconds(25));}}PostMessageW(w,WM_APP+2,0,0);}catch(...){PostMessageW(w,WM_APP+2,1,0);}});}catch(...){MessageBoxW(w,L"Samples 1..240; interval 5..3600 seconds.",L"WiFiSurvey",MB_OK|MB_ICONERROR);}}
void save(HWND w){wchar_t path[32768]{};OPENFILENAMEW f{};f.lStructSize=sizeof f;f.hwndOwner=w;f.lpstrFilter=L"Redacted JSON\0*.json\0\0";f.lpstrFile=path;f.nMaxFile=32768;f.lpstrDefExt=L"json";f.Flags=OFN_OVERWRITEPROMPT|OFN_NOCHANGEDIR;if(GetSaveFileNameW(&f)&&!export_new(path,json(gsession)))MessageBoxW(w,L"Cannot create new file; no overwrite.",L"WiFiSurvey",MB_OK|MB_ICONERROR);}
void copy(HWND owner){auto text=wide(plain(gsession,false));if(!OpenClipboard(owner))return;if(EmptyClipboard()){auto h=GlobalAlloc(GMEM_MOVEABLE,(text.size()+1)*sizeof(wchar_t));if(h){auto p=GlobalLock(h);if(p){std::memcpy(p,text.c_str(),(text.size()+1)*sizeof(wchar_t));GlobalUnlock(h);if(!SetClipboardData(CF_UNICODETEXT,h))GlobalFree(h);}else GlobalFree(h);}}CloseClipboard();}
LRESULT CALLBACK wnd(HWND w,UINT m,WPARAM wp,LPARAM lp){switch(m){case WM_CREATE:{auto mk=[&](const wchar_t*c,const wchar_t*t,DWORD st,int x,int y,int width,int h,int id=0){auto hnd=CreateWindowExW(0,c,t,WS_CHILD|WS_VISIBLE|st,x,y,width,h,w,(HMENU)(INT_PTR)id,GetModuleHandleW(nullptr),nullptr);SendMessageW(hnd,WM_SETFONT,(WPARAM)GetStockObject(DEFAULT_GUI_FONT),TRUE);return hnd;};mk(L"STATIC",L"WIFISURVEY 0.2 | Current link status, no nearby network scans",0,16,12,800,25);mk(L"STATIC",L"Samples",0,16,45,65,24);gcount=mk(L"EDIT",L"12",WS_BORDER,85,43,65,26,10);mk(L"STATIC",L"Interval (s)",0,165,45,80,24);gdelay=mk(L"EDIT",L"10",WS_BORDER,245,43,65,26,11);gonce=mk(L"BUTTON",L"Check once",0,325,42,110,28,12);gstart=mk(L"BUTTON",L"Start monitor",0,445,42,130,28,13);gstop=mk(L"BUTTON",L"Stop",0,585,42,80,28,14);gshow=mk(L"BUTTON",L"Reveal identifiers locally",BS_AUTOCHECKBOX,16,81,200,26,15);gsave=mk(L"BUTTON",L"Save JSON",0,230,80,115,28,16);gcopy=mk(L"BUTTON",L"Copy redacted",0,355,80,130,28,17);gselect=mk(L"COMBOBOX",L"",CBS_DROPDOWNLIST,500,80,120,180,18);gmetric=mk(L"COMBOBOX",L"",CBS_DROPDOWNLIST,630,80,140,110,19);for(auto v:{L"RSSI dBm",L"Signal %"})SendMessageW(gmetric,CB_ADDSTRING,0,(LPARAM)v);SendMessageW(gmetric,CB_SETCURSEL,1,0);gout=mk(L"EDIT",L"No automatic capture. Reports never include SSID/BSSID/adapter labels.",WS_BORDER|ES_MULTILINE|ES_READONLY|WS_VSCROLL|WS_HSCROLL,16,121,790,260,20);gchart=mk(L"STATIC",L"",SS_OWNERDRAW|WS_BORDER,16,389,790,145,21);enabled(false);return 0;}
 case WM_SIZE:if(gout){int h=std::max(100,int(HIWORD(lp))-290),width=std::max(100,int(LOWORD(lp))-32);MoveWindow(gout,16,121,width,h,TRUE);MoveWindow(gchart,16,129+h,width,145,TRUE);}return 0;case WM_DRAWITEM:if(wp==21){auto*d=reinterpret_cast<DRAWITEMSTRUCT*>(lp);chart(d->hDC,d->rcItem);return TRUE;}break;
 case WM_COMMAND:switch(LOWORD(wp)){case 12:start(w,true);break;case 13:start(w,false);break;case 14:gcancel=true;break;case 15:render();break;case 16:if(!gactive&&!gsession.samples.empty())save(w);break;case 17:if(!gactive&&!gsession.samples.empty())copy(w);break;case 18:case 19:InvalidateRect(gchart,nullptr,TRUE);break;}return 0;
 case WM_APP+1:{auto*p=reinterpret_cast<Sample*>(lp);gsession.samples.push_back(std::move(*p));delete p;render();return 0;}case WM_APP+2:if(gworker.joinable())gworker.join();enabled(false);if(wp)show("Status query failed.");else if(gsession.samples.empty())show("Stopped before completed sample.");return 0;case WM_CLOSE:gcancel=true;if(gworker.joinable())gworker.join();{MSG q;while(PeekMessageW(&q,w,WM_APP+1,WM_APP+1,PM_REMOVE))delete reinterpret_cast<Sample*>(q.lParam);}DestroyWindow(w);return 0;case WM_DESTROY:PostQuitMessage(0);return 0;}return DefWindowProcW(w,m,wp,lp);}
int gui(){WNDCLASSW c{};c.lpfnWndProc=wnd;c.hInstance=GetModuleHandleW(nullptr);c.lpszClassName=L"WiFiSurveyNative";c.hCursor=LoadCursorW(nullptr,IDC_ARROW);c.hbrBackground=(HBRUSH)(COLOR_WINDOW+1);if(!RegisterClassW(&c))return 2;HWND w=CreateWindowW(c.lpszClassName,L"WiFiSurvey 0.2",WS_OVERLAPPEDWINDOW,CW_USEDEFAULT,CW_USEDEFAULT,880,620,nullptr,nullptr,c.hInstance,nullptr);if(!w)return 2;ShowWindow(w,SW_SHOW);MSG msg;while(GetMessageW(&msg,nullptr,0,0)>0){TranslateMessage(&msg);DispatchMessageW(&msg);}return 0;}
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
void selftest(){auto a=parse_iw_dev("phy#0\n Interface wlan0\n type managed\n Interface mon0\n type monitor\n Interface -bad\n type managed\n");check(a.size()==1&&a[0].id=="wlan0","managed only");parse_link(a[0],"Connected to 00:11:22:33:44:55 (on wlan0)\nSSID: TestNet\nfreq: 2412\nsignal: -64 dBm\ntx bitrate: 300.0 MBit/s\nrx bitrate: 150 MBit/s\n");auto&x=a[0];check(x.state=="connected"&&x.rssi==-64&&x.percent==std::nullopt,"RSSI not percent");check(x.channel==1&&x.band=="2.4 GHz","frequency");check(x.rx==150&&x.tx==300,"rates");Adapter z;frequency(z,5955);check(z.channel==1&&z.band=="6 GHz","6 GHz");Adapter q;parse_link(q,"Not connected.\n");check(q.state=="disconnected"&&!q.rssi,"disconnect");Adapter unknown;parse_link(unknown,"error\nsignal: -40 dBm\n");check(unknown.state=="unknown"&&!unknown.rssi,"unknown no false signal");Session s{{{"linux-iw","complete","2026-01-01T00:00:00Z",0,a}}};auto y=s.samples[0];y.adapters[0].rssi=-70;y.adapters[0].tx=200;y.adapters[0].ssid="OtherSecret";y.adapters[0].ssid_key="OtherSecret";y.seconds=5;s.samples.push_back(y);auto ch=changes(s);check(ch.size()==3,"change thresholds");auto doc=json(s);check(doc.find("wlan0")==std::string::npos&&doc.find("TestNet")==std::string::npos&&doc.find("OtherSecret")==std::string::npos&&doc.find("00:11:22:33:44:55")==std::string::npos,"redact");check(doc.find("ssid_changed")!=std::string::npos,"change boolean");check(doc.find("\"signal_percent\":null")!=std::string::npos,"missing percent");bool invalid=false;try{validate(241,5);}catch(...){invalid=true;}check(invalid,"sample cap");invalid=false;try{validate(1,4);}catch(...){invalid=true;}check(invalid,"interval cap");std::atomic<bool>c{true};
#ifdef __linux__
 check(query({"/nonexistent"},1,c).status=="cancelled","cancel before subprocess");
#else
 check(c.load(),"cancel fixture");
#endif
 std::cout<<"Self-test passed (14 assertions)\n";}
int run(std::vector<std::string>a){try{if(a.size()&&a[0]=="--help"){std::cout<<"wifisurvey [--samples 1..240 --interval 5..3600 --json --show-identifiers --output FILE] | --gui | --self-test\n";return 0;}if(a.size()&&(a[0]=="gui"||a[0]=="--gui"))return gui();if(a.size()&&a[0]=="--self-test"){selftest();return 0;}
#if defined(_WIN32) && defined(DESKTOP_ENTRY)
 if(a.empty())return gui();
#endif
 int n=1;double delay=10;bool j=false,reveal=false;std::string path;for(size_t i=0;i<a.size();++i){if(a[i]=="--json")j=true;else if(a[i]=="--show-identifiers")reveal=true;else if(i+1<a.size()&&a[i]=="--samples"){auto v=numeric(a[++i],1,240);if(!v||std::floor(*v)!=*v)throw std::runtime_error("invalid sample count");n=int(*v);}else if(i+1<a.size()&&a[i]=="--interval"){auto v=numeric(a[++i],5,3600);if(!v)throw std::runtime_error("invalid interval");delay=*v;}else if(i+1<a.size()&&a[i]=="--output")path=a[++i];else throw std::runtime_error("unknown option");}validate(n,delay);
#ifdef _WIN32
 SetConsoleCtrlHandler(stop_signal,TRUE);
#else
 signal(SIGINT,stop_signal);
#endif
 Session s;auto start=Clock::now();for(int i=0;i<n&&!cli_stop;++i){auto x=capture(cli_stop);x.seconds=std::chrono::duration<double>(Clock::now()-start).count();if(!cli_stop)s.samples.push_back(std::move(x));if(i+1<n){auto end=Clock::now()+std::chrono::duration<double>(delay);while(!cli_stop&&Clock::now()<end)std::this_thread::sleep_for(std::chrono::milliseconds(25));}}auto doc=json(s);if(path.empty())std::cout<<(j?doc:plain(s,reveal))<<'\n';else if(!export_new(fs::u8path(path),doc))throw std::runtime_error("cannot create new output");if(cli_stop)return 130;return !s.samples.empty()&&std::all_of(s.samples.begin(),s.samples.end(),[](auto&x){return x.status=="complete";})?0:1;}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 2;}}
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
