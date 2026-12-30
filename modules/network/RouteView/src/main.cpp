#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <map>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <tuple>
#include <vector>
#ifdef _WIN32
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <iphlpapi.h>
#include <netioapi.h>
#include <commdlg.h>
#include <shellapi.h>
#else
#include <arpa/inet.h>
#include <unistd.h>
#include <fcntl.h>
#ifdef __linux__
#include <sys/socket.h>
#include <poll.h>
#include <linux/rtnetlink.h>
#include <linux/netlink.h>
#endif
#endif
namespace fs=std::filesystem;
using Clock=std::chrono::steady_clock;
constexpr size_t MAX=5000,FILECAP=4*1024*1024;
struct Route {int family=4,prefix=0;std::string destination,gateway,iface,metric,ifmetric,table,kind,weight;};
struct Snapshot {std::string backend,status,utc,coverage;std::vector<Route> rows;};
std::string utc(){std::time_t t=std::time(nullptr);std::tm tm{};
#ifdef _WIN32
 gmtime_s(&tm,&t);
#else
 gmtime_r(&t,&tm);
#endif
 char b[32];std::strftime(b,sizeof b,"%Y-%m-%dT%H:%M:%SZ",&tm);return b;}
std::string clean(std::string s,size_t cap=240){std::string out;for(size_t i=0;i<s.size()&&out.size()<cap;){unsigned char b=s[i];if(b<128){out+=(b<32||b==127)?'?':char(b);++i;continue;}int n=b>=0xc2&&b<=0xdf?2:b>=0xe0&&b<=0xef?3:b>=0xf0&&b<=0xf4?4:0;bool ok=n&&i+size_t(n)<=s.size();if(ok){for(int j=1;j<n;++j)if((static_cast<unsigned char>(s[i+j])&0xc0)!=0x80)ok=false;unsigned char a=s[i+1];if((b==0xe0&&a<0xa0)||(b==0xed&&a>=0xa0)||(b==0xf0&&a<0x90)||(b==0xf4&&a>=0x90))ok=false;}if(!ok){out+='?';++i;}else{if(out.size()+size_t(n)>cap)break;out+=s.substr(i,n);i+=n;}}return out;}
std::string esc(const std::string&s){std::string r="\"";for(unsigned char c:s){if(c=='"'||c=='\\'){r+='\\';r+=char(c);}else if(c<32||c==127){char b[7];std::snprintf(b,sizeof b,"\\u%04x",c);r+=b;}else r+=char(c);}return r+'"';}
uint64_t number(const std::string&s,int base=10){if(s.empty()||s.size()>20||s.find_first_not_of(base==16?"0123456789abcdefABCDEF":"0123456789")!=std::string::npos)throw std::runtime_error("invalid number");size_t pos=0;auto v=std::stoull(s,&pos,base);if(pos!=s.size())throw std::runtime_error("invalid number");return v;}
std::string text_ip(const unsigned char*a,int family){char b[INET6_ADDRSTRLEN]{};
#ifdef _WIN32
 if(!InetNtopA(family==4?AF_INET:AF_INET6,(void*)a,b,sizeof b))throw std::runtime_error("invalid IP");
#else
 if(!inet_ntop(family==4?AF_INET:AF_INET6,a,b,sizeof b))throw std::runtime_error("invalid IP");
#endif
 return b;}
void parse_ip(const std::string&s,int family,unsigned char*a){
#ifdef _WIN32
 if(InetPtonA(family==4?AF_INET:AF_INET6,s.c_str(),a)!=1)throw std::runtime_error("invalid IP");
#else
 if(inet_pton(family==4?AF_INET:AF_INET6,s.c_str(),a)!=1)throw std::runtime_error("invalid IP");
#endif
}
std::string prefix_ip(std::string s,int family,int plen){int n=family==4?4:16;if(plen<0||plen>n*8)throw std::runtime_error("invalid prefix");unsigned char a[16]{};parse_ip(s,family,a);for(int i=plen;i<n*8;++i)a[i/8]&=static_cast<unsigned char>(~(1u<<(7-i%8)));return text_ip(a,family);}
std::string gateway_ip(const unsigned char*a,int family){return std::all_of(a,a+(family==4?4:16),[](auto c){return c==0;})?"":text_ip(a,family);}
std::vector<std::string> fields(const Route&r){return {std::to_string(r.family),std::to_string(r.prefix),r.destination,r.gateway,r.iface,r.metric,r.ifmetric,r.table,r.kind,r.weight};}
std::string proc4_addr(const std::string&s){if(s.size()!=8)throw std::runtime_error("invalid hex");auto v=number(s,16);unsigned char a[4];for(int i=0;i<4;++i)a[i]=static_cast<unsigned char>(v>>(8*i));return text_ip(a,4);}
int proc4_mask(const std::string&s){unsigned char a[4];parse_ip(proc4_addr(s),4,a);int p=0;bool zero=false;for(int i=0;i<32;++i){bool bit=a[i/8]&(1u<<(7-i%8));if(bit&&zero)throw std::runtime_error("non-contiguous mask");if(bit)++p;else zero=true;}return p;}
std::string proc6_addr(const std::string&s){if(s.size()!=32)throw std::runtime_error("invalid hex");unsigned char a[16];for(int i=0;i<16;++i)a[i]=static_cast<unsigned char>(number(s.substr(i*2,2),16));return text_ip(a,6);}
bool proc4(std::istream&f,std::vector<Route>&v){std::string line;if(!std::getline(f,line)||line.find("Iface")==std::string::npos)return false;bool ok=true;while(std::getline(f,line)){if(v.size()>=MAX)return false;try{std::istringstream s(line);std::string iface,dest,gw,flags,ref,use,metric,mask;if(!(s>>iface>>dest>>gw>>flags>>ref>>use>>metric>>mask))throw std::runtime_error("bad proc");auto fl=number(flags,16);if(!(fl&1))continue;int p=proc4_mask(mask);auto g=proc4_addr(gw);if(g=="0.0.0.0")g="";v.push_back({4,p,prefix_ip(proc4_addr(dest),4,p),g,clean(iface),std::to_string(number(metric)),"","main",fl&0x200?"reject":"",""});}catch(...){ok=false;}}return ok;}
bool proc6(std::istream&f,std::vector<Route>&v){std::string line;bool ok=true;while(std::getline(f,line)){if(v.size()>=MAX)return false;try{std::istringstream s(line);std::string dest,prefix,source,sourceplen,next,metric,ref,use,flags,iface;if(!(s>>dest>>prefix>>source>>sourceplen>>next>>metric>>ref>>use>>flags>>iface))throw std::runtime_error("bad proc");auto fl=number(flags,16);if(!(fl&1))continue;if(source!=std::string(32,'0')||sourceplen!="00"){ok=false;continue;}auto p=number(prefix,16);if(p>128)throw std::runtime_error("invalid prefix");auto g=proc6_addr(next);if(g=="::")g="";v.push_back({6,int(p),prefix_ip(proc6_addr(dest),6,int(p)),g,clean(iface),std::to_string(number(metric,16)),"","",fl&0x200?"reject":"",""});}catch(...){ok=false;}}return ok;}
#ifdef _WIN32
std::string utf8(const wchar_t*s){int n=WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,s,-1,nullptr,0,nullptr,nullptr);if(n<=0)return {};std::string r(n,'\0');WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,s,-1,r.data(),n,nullptr,nullptr);r.pop_back();return r;}
std::wstring wide(const std::string&s){int n=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s.c_str(),-1,nullptr,0);if(n<=0)return {};std::wstring r(n,L'\0');MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s.c_str(),-1,r.data(),n);r.pop_back();return r;}
#endif
#ifdef __linux__
std::string type_name(unsigned t){switch(t){case RTN_UNICAST:return "unicast";case RTN_LOCAL:return "local";case RTN_BROADCAST:return "broadcast";case RTN_BLACKHOLE:return "blackhole";case RTN_UNREACHABLE:return "unreachable";case RTN_PROHIBIT:return "prohibit";default:return std::to_string(t);}}
std::string attr_ip(const rtattr*a,int family){int n=family==4?4:16;if(RTA_PAYLOAD(a)!=n)throw std::runtime_error("bad route IP");return text_ip(static_cast<unsigned char*>(RTA_DATA(a)),family);}
uint32_t attr_u32(const rtattr*a){if(RTA_PAYLOAD(a)!=4)throw std::runtime_error("bad route integer");uint32_t v;std::memcpy(&v,RTA_DATA(a),4);return v;}
bool nl_row(nlmsghdr*h,std::vector<Route>&rows){if(NLMSG_PAYLOAD(h,0)<sizeof(rtmsg))return false;auto*m=reinterpret_cast<rtmsg*>(NLMSG_DATA(h));int family=m->rtm_family==AF_INET?4:m->rtm_family==AF_INET6?6:0;if(!family)return true;if(m->rtm_src_len)return false;Route r;r.family=family;r.prefix=m->rtm_dst_len;r.destination=family==4?"0.0.0.0":"::";r.table=std::to_string(m->rtm_table);r.kind=type_name(m->rtm_type);const rtattr*multi=nullptr;int len=RTM_PAYLOAD(h);
 try{for(auto*a=RTM_RTA(m);RTA_OK(a,len);a=RTA_NEXT(a,len)){switch(a->rta_type){case RTA_DST:r.destination=attr_ip(a,family);break;case RTA_GATEWAY:r.gateway=attr_ip(a,family);break;case RTA_OIF:r.iface=std::to_string(attr_u32(a));break;case RTA_PRIORITY:r.metric=std::to_string(attr_u32(a));break;case RTA_TABLE:r.table=std::to_string(attr_u32(a));break;case RTA_MULTIPATH:multi=a;break;default:break;}}if(len)return false;r.destination=prefix_ip(r.destination,family,r.prefix);if(r.gateway=="0.0.0.0"||r.gateway=="::")r.gateway.clear();if(!multi){if(rows.size()>=MAX)return false;rows.push_back(r);return true;}
 int remaining=RTA_PAYLOAD(multi);auto*hop=reinterpret_cast<rtnexthop*>(RTA_DATA(multi));while(RTNH_OK(hop,remaining)){Route x=r;x.iface=std::to_string(hop->rtnh_ifindex);x.weight=std::to_string(unsigned(hop->rtnh_hops)+1);int l=hop->rtnh_len-sizeof(rtnexthop);for(auto*a=RTNH_DATA(hop);RTA_OK(a,l);a=RTA_NEXT(a,l))if(a->rta_type==RTA_GATEWAY)x.gateway=attr_ip(a,family);if(l||rows.size()>=MAX)return false;rows.push_back(std::move(x));int used=RTNH_ALIGN(hop->rtnh_len);if(used>remaining)return false;remaining-=used;hop=RTNH_NEXT(hop);}return remaining==0;
 }catch(...){return false;}}
std::string netlink_routes(int family,std::vector<Route>&rows,std::atomic<bool>&cancel){int fd=socket(AF_NETLINK,SOCK_RAW|SOCK_CLOEXEC,NETLINK_ROUTE);if(fd<0)return errno==EPERM||errno==EACCES?"permission_denied":"unavailable";struct Guard{int fd;~Guard(){close(fd);}}g{fd};sockaddr_nl local{};local.nl_family=AF_NETLINK;if(bind(fd,reinterpret_cast<sockaddr*>(&local),sizeof local)<0)return errno==EPERM||errno==EACCES?"permission_denied":"unavailable";struct {nlmsghdr h;rtmsg m;} req{};req.h.nlmsg_len=NLMSG_LENGTH(sizeof(rtmsg));req.h.nlmsg_type=RTM_GETROUTE;req.h.nlmsg_flags=NLM_F_REQUEST|NLM_F_DUMP;req.h.nlmsg_seq=100;req.m.rtm_family=family==4?AF_INET:AF_INET6;sockaddr_nl kernel{};kernel.nl_family=AF_NETLINK;if(sendto(fd,&req,req.h.nlmsg_len,0,reinterpret_cast<sockaddr*>(&kernel),sizeof kernel)<0)return errno==EPERM||errno==EACCES?"permission_denied":"unavailable";auto deadline=Clock::now()+std::chrono::seconds(3);size_t total=0;bool partial=false;std::vector<unsigned char>buf(65536);
 while(!cancel&&Clock::now()<deadline){pollfd p{fd,POLLIN,0};int polled=poll(&p,1,100);if(polled<0)return "partial";if(!polled)continue;sockaddr_nl peer{};iovec io{buf.data(),buf.size()};msghdr msg{};msg.msg_name=&peer;msg.msg_namelen=sizeof peer;msg.msg_iov=&io;msg.msg_iovlen=1;auto n=recvmsg(fd,&msg,MSG_DONTWAIT);if(n<0)return "partial";if(peer.nl_pid!=0||msg.msg_flags&MSG_TRUNC)return "partial";total+=size_t(n);if(total>8*1024*1024)return "partial";int remain=int(n);for(auto*h=reinterpret_cast<nlmsghdr*>(buf.data());NLMSG_OK(h,remain);h=NLMSG_NEXT(h,remain)){if(h->nlmsg_seq!=100)continue;if(h->nlmsg_flags&NLM_F_DUMP_INTR)partial=true;if(h->nlmsg_type==NLMSG_DONE){if(NLMSG_PAYLOAD(h,0)>=sizeof(int)){int status=0;std::memcpy(&status,NLMSG_DATA(h),sizeof status);if(status)return status==-EPERM||status==-EACCES?"permission_denied":"partial";}return partial?"partial":"complete";}if(h->nlmsg_type==NLMSG_ERROR){if(NLMSG_PAYLOAD(h,0)<sizeof(nlmsgerr))return "partial";auto*e=reinterpret_cast<nlmsgerr*>(NLMSG_DATA(h));return e->error==-EPERM||e->error==-EACCES?"permission_denied":"partial";}if(h->nlmsg_type==RTM_NEWROUTE&&!nl_row(h,rows))partial=true;if(rows.size()>=MAX)return "partial";}if(remain)return "partial";}return cancel?"cancelled":"partial";}
#endif
Snapshot capture(std::atomic<bool>&cancel){Snapshot s{"unsupported","unavailable",utc(),"",{}};
#ifdef _WIN32
 s.backend="windows-iphelper";PMIB_IPFORWARD_TABLE2 t=nullptr;DWORD code=GetIpForwardTable2(AF_UNSPEC,&t);if(code!=NO_ERROR){s.status=code==ERROR_ACCESS_DENIED?"permission_denied":"unavailable";return s;}s.status="complete";s.coverage="IPv4,IPv6";std::map<std::pair<ULONG64,int>,std::string> metrics;for(ULONG i=0;i<t->NumEntries&&i<MAX&&!cancel;++i){auto&row=t->Table[i];try{Route r;r.family=row.DestinationPrefix.Prefix.si_family==AF_INET?4:row.DestinationPrefix.Prefix.si_family==AF_INET6?6:0;if(!r.family){s.status="partial";continue;}r.prefix=row.DestinationPrefix.PrefixLength;auto&dest=row.DestinationPrefix.Prefix;auto&next=row.NextHop;r.destination=prefix_ip(text_ip(r.family==4?reinterpret_cast<unsigned char*>(&dest.Ipv4.sin_addr):reinterpret_cast<unsigned char*>(&dest.Ipv6.sin6_addr),r.family),r.family,r.prefix);if(next.si_family==dest.si_family)r.gateway=gateway_ip(r.family==4?reinterpret_cast<unsigned char*>(&next.Ipv4.sin_addr):reinterpret_cast<unsigned char*>(&next.Ipv6.sin6_addr),r.family);wchar_t alias[IF_MAX_STRING_SIZE+1]{};r.iface=ConvertInterfaceLuidToAlias(&row.InterfaceLuid,alias,IF_MAX_STRING_SIZE+1)==NO_ERROR?clean(utf8(alias)):std::to_string(row.InterfaceIndex);r.metric=std::to_string(row.Metric);auto key=std::make_pair(row.InterfaceLuid.Value,r.family);auto p=metrics.find(key);if(p==metrics.end()){MIB_IPINTERFACE_ROW item{};InitializeIpInterfaceEntry(&item);item.Family=dest.si_family;item.InterfaceLuid=row.InterfaceLuid;std::string val;if(GetIpInterfaceEntry(&item)==NO_ERROR)val=std::to_string(item.Metric);p=metrics.emplace(key,val).first;}r.ifmetric=p->second;s.rows.push_back(std::move(r));}catch(...){s.status="partial";}}if(t->NumEntries>MAX)s.status="partial";FreeMibTable(t);if(cancel)s.status="cancelled";
#elif defined(__linux__)
 s.backend="linux-netlink";auto a=netlink_routes(4,s.rows,cancel);auto n4=s.rows.size();auto b=cancel?"cancelled":netlink_routes(6,s.rows,cancel);if(a=="complete"||n4)s.coverage="IPv4";if(b=="complete"||s.rows.size()>n4)s.coverage+=s.coverage.empty()?"IPv6":",IPv6";if(cancel){s.status="cancelled";return s;}if(a=="complete"&&b=="complete"){s.status="complete";return s;}if(!s.rows.empty()||!s.coverage.empty()){s.status="partial";return s;}s.backend="linux-proc";std::ifstream f4("/proc/net/route"),f6("/proc/net/ipv6_route");if(f4){proc4(f4,s.rows);s.coverage="IPv4";}if(f6){proc6(f6,s.rows);s.coverage+=s.coverage.empty()?"IPv6":",IPv6";}s.status=s.coverage.empty()?(a=="permission_denied"||b=="permission_denied"?"permission_denied":"unavailable"):"partial";
#endif
 return s;}
struct Cursor{const std::string&s;size_t p=0;void ws(){while(p<s.size()&&(s[p]==' '||s[p]=='\t'||s[p]=='\n'||s[p]=='\r'))++p;}void take(char c){ws();if(p==s.size()||s[p++]!=c)throw std::runtime_error("invalid snapshot JSON");}bool test(char c){ws();if(p<s.size()&&s[p]==c){++p;return true;}return false;}void literal(const char*t){ws();std::string x=t;if(s.compare(p,x.size(),x))throw std::runtime_error("invalid snapshot");p+=x.size();}
 std::string str(){take('"');std::string r;while(p<s.size()){char c=s[p++];if(c=='"')return r;if(c=='\\'){if(p==s.size())break;c=s[p++];if(c=='"'||c=='\\'||c=='/')r+=c;else if(c=='u'){if(p+4>s.size())break;std::string h=s.substr(p,4);if(h.find_first_not_of("0123456789abcdefABCDEF")!=std::string::npos)throw std::runtime_error("bad escape");unsigned n=std::stoul(h,nullptr,16);p+=4;if(n>=0xd800&&n<=0xdfff)throw std::runtime_error("unsupported surrogate escape");if(n<128)r+=char(n);else if(n<2048){r+=char(0xc0|(n>>6));r+=char(0x80|(n&63));}else{r+=char(0xe0|(n>>12));r+=char(0x80|((n>>6)&63));r+=char(0x80|(n&63));}}else throw std::runtime_error("unsupported escape");}else if(static_cast<unsigned char>(c)<32)throw std::runtime_error("control in JSON");else r+=c;if(r.size()>1024)throw std::runtime_error("field cap");}throw std::runtime_error("unterminated string");}
 void key(const char*k){if(str()!=k)throw std::runtime_error("unexpected key");take(':');}};
struct Alias {std::map<std::pair<std::string,std::string>,std::string> labels;std::map<std::string,int> counters;std::string get(const std::string&type,const std::string&v){if(v.empty())return "";auto key=std::make_pair(type,v);auto it=labels.find(key);if(it!=labels.end())return it->second;auto label=type+"-"+std::to_string(++counters[type]);labels[key]=label;return label;}};
std::string render_rows(const std::vector<Route>&rows,bool raw,Alias&a){std::ostringstream o;o<<'[';bool comma=false;for(auto&r:rows){if(comma)o<<',';comma=true;auto v=fields(r);if(!raw){v[2]=a.get("prefix",r.destination+"/"+std::to_string(r.prefix));v[3]=a.get("gateway",r.gateway);v[4]=a.get("interface",r.iface);v[7]=a.get("table",r.table);v[8]=a.get("kind",r.kind);}o<<'[';bool b=false;for(auto&s:v){if(b)o<<',';b=true;o<<esc(s);}o<<']';}o<<']';return o.str();}
std::string json(const Snapshot&s,bool raw,Alias&a){return "{\"schema\":2,\"identifiers\":"+std::string(raw?"true":"false")+",\"backend\":"+esc(s.backend)+",\"status\":"+esc(s.status)+",\"captured\":"+esc(s.utc)+",\"coverage\":"+esc(s.coverage)+",\"routes\":"+render_rows(s.rows,raw,a)+"}";}
Snapshot parse(const std::string&raw){if(raw.size()>FILECAP)throw std::runtime_error("snapshot size cap");Cursor c{raw};c.take('{');c.key("schema");c.literal("2");c.take(',');c.key("identifiers");c.literal("true");c.take(',');c.key("backend");Snapshot s;s.backend=c.str();c.take(',');c.key("status");s.status=c.str();c.take(',');c.key("captured");s.utc=c.str();c.take(',');c.key("coverage");s.coverage=c.str();c.take(',');c.key("routes");c.take('[');if(s.backend!="linux-netlink"&&s.backend!="linux-proc"&&s.backend!="windows-iphelper"&&s.backend!="unsupported")throw std::runtime_error("unknown backend");if(s.status!="complete"&&s.status!="partial"&&s.status!="permission_denied"&&s.status!="unavailable"&&s.status!="cancelled")throw std::runtime_error("invalid status");if(s.coverage!=""&&s.coverage!="IPv4"&&s.coverage!="IPv6"&&s.coverage!="IPv4,IPv6")throw std::runtime_error("invalid coverage");if(s.utc.size()!=20||s.utc.find_first_not_of("0123456789TZ:-")!=std::string::npos)throw std::runtime_error("invalid timestamp");if(s.status=="complete"&&(s.coverage!="IPv4,IPv6"||s.backend=="linux-proc"||s.backend=="unsupported"))throw std::runtime_error("inconsistent status");
 if(!c.test(']')){do{if(s.rows.size()>=MAX)throw std::runtime_error("route cap");c.take('[');std::vector<std::string> v;for(int i=0;i<10;++i){if(i)c.take(',');v.push_back(c.str());}c.take(']');for(auto&f:v)if(f!=clean(f,1024))throw std::runtime_error("invalid field");auto fam=number(v[0]),plen=number(v[1]);if((fam!=4&&fam!=6)||plen>(fam==4?32:128))throw std::runtime_error("invalid prefix");if(s.coverage.find(fam==4?"IPv4":"IPv6")==std::string::npos)throw std::runtime_error("route outside coverage");auto dest=prefix_ip(v[2],int(fam),int(plen));std::string gw;if(!v[3].empty()){unsigned char addr[16]{};parse_ip(v[3],int(fam),addr);gw=gateway_ip(addr,int(fam));}for(int i:{5,6,9})if(!v[i].empty()&&number(v[i])>UINT32_MAX)throw std::runtime_error("invalid metric");s.rows.push_back({int(fam),int(plen),dest,gw,v[4],v[5],v[6],v[7],v[8],v[9]});}while(c.test(','));c.take(']');}c.take('}');c.ws();if(c.p!=raw.size())throw std::runtime_error("trailing data");return s;}
Snapshot load(const fs::path&p){auto st=fs::symlink_status(p);if(!fs::is_regular_file(st)||fs::is_symlink(st)||fs::file_size(p)>FILECAP)throw std::runtime_error("select small regular raw snapshot");
#ifdef _WIN32
 if(GetFileAttributesW(p.c_str())&FILE_ATTRIBUTE_REPARSE_POINT)throw std::runtime_error("reparse file refused");
#endif
 std::ifstream f(p,std::ios::binary);if(!f)throw std::runtime_error("snapshot unavailable");std::string raw(FILECAP+1,'\0');f.read(raw.data(),raw.size());raw.resize(size_t(f.gcount()));return parse(raw);}
struct Diff{std::vector<Route> added,removed;int common=0;bool comparable=false;};
Diff compare(const Snapshot&a,const Snapshot&b){Diff d;d.comparable=a.status=="complete"&&b.status=="complete"&&a.backend==b.backend&&a.coverage==b.coverage;std::map<std::vector<std::string>,std::pair<int,Route>> old,now;for(auto&r:a.rows){auto&x=old[fields(r)];++x.first;x.second=r;}for(auto&r:b.rows){auto&x=now[fields(r)];++x.first;x.second=r;}for(auto&x:old){int n=now[x.first].first;d.common+=std::min(n,x.second.first);for(int i=n;i<x.second.first;++i)d.removed.push_back(x.second.second);}for(auto&x:now){int n=old[x.first].first;for(int i=n;i<x.second.first;++i)d.added.push_back(x.second.second);}return d;}
std::string json(const Snapshot&a,const Snapshot&b,const Diff&d,bool raw){Alias label;auto x=json(a,raw,label),y=json(b,raw,label);return "{\"schema\":2,\"type\":\"comparison\",\"comparable\":"+std::string(d.comparable?"true":"false")+",\"common\":"+std::to_string(d.common)+",\"before\":"+x+",\"after\":"+y+",\"added\":"+render_rows(d.added,raw,label)+",\"removed\":"+render_rows(d.removed,raw,label)+"}";}
std::string one(const Route&r,bool raw,Alias&a){return (raw?r.destination:a.get("prefix",r.destination+"/"+std::to_string(r.prefix)))+"/"+std::to_string(r.prefix)+(r.prefix==0?" [default]":"")+" | next hop "+(r.gateway.empty()?"Unknown/none":raw?r.gateway:a.get("gateway",r.gateway))+" | iface "+(raw?r.iface:a.get("interface",r.iface))+" | metric "+(r.metric.empty()?"Unknown":r.metric)+" / interface "+(r.ifmetric.empty()?"Unknown":r.ifmetric)+" | table "+(raw?r.table:a.get("table",r.table))+" | kind "+(raw?r.kind:a.get("kind",r.kind))+(r.weight.empty()?"":" | weight "+r.weight);}
std::string plain(const Snapshot&s,bool raw,bool defaults){Alias a;std::ostringstream o;o<<s.backend<<" | "<<s.status<<" | "<<s.coverage<<" | "<<s.utc<<" | "<<s.rows.size()<<" rows\nMetric alone does not determine the selected path.\n";for(auto&r:s.rows)if(!defaults||r.prefix==0)o<<one(r,raw,a)<<'\n';return o.str();}
std::string plain(const Diff&d,bool raw,bool defaults){Alias a;std::ostringstream o;o<<(d.comparable?"Comparable capture":"Coverage/status differs or partial; interpret cautiously")<<" | +"<<d.added.size()<<" -"<<d.removed.size()<<" common "<<d.common<<"\nExact row changes, not a causal diagnosis.\n";for(auto&r:d.removed)if(!defaults||r.prefix==0)o<<"- "<<one(r,raw,a)<<'\n';for(auto&r:d.added)if(!defaults||r.prefix==0)o<<"+ "<<one(r,raw,a)<<'\n';return o.str();}
bool export_new(const fs::path&p,const std::string&s){
#ifdef _WIN32
 HANDLE h=CreateFileW(p.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);if(h==INVALID_HANDLE_VALUE)return false;DWORD n=0;BOOL ok=WriteFile(h,s.data(),DWORD(s.size()),&n,nullptr);CloseHandle(h);return ok&&n==s.size();
#else
 int fd=open(p.c_str(),O_WRONLY|O_CREAT|O_EXCL,0600);if(fd<0)return false;size_t n=0;while(n<s.size()){auto w=write(fd,s.data()+n,s.size()-n);if(w<=0){close(fd);return false;}n+=size_t(w);}return close(fd)==0;
#endif
}
#ifdef _WIN32
HWND gscan,gbase,gloadbase,gloadnow,gcompare,gsave,gstop,gout,graw,gdefault,gexport;std::atomic<bool>gcancel{false};std::thread gworker;Snapshot gcurrent,gbaseline;Diff gdiff;bool ghave=false,gbhave=false,gactive=false,gcomp=false;
void show(std::string s){std::string t;for(char c:s){if(c=='\n')t+='\r';t+=c;}auto w=wide(t);SetWindowTextW(gout,w.c_str());}
bool checked(HWND h){return SendMessageW(h,BM_GETCHECK,0,0)==BST_CHECKED;}
void render(){if(!ghave)return;show(gcomp?plain(gdiff,checked(graw),checked(gdefault)):plain(gcurrent,checked(graw),checked(gdefault)));}
void enabled(bool on){gactive=on;EnableWindow(gscan,!on);EnableWindow(gstop,on);EnableWindow(gbase,!on&&ghave);EnableWindow(gloadbase,!on);EnableWindow(gloadnow,!on);EnableWindow(gcompare,!on&&ghave&&gbhave);EnableWindow(gsave,!on&&ghave);EnableWindow(graw,!on);EnableWindow(gdefault,!on);}
void start(HWND w){if(gactive)return;gcancel=false;gcomp=false;enabled(true);show("Reading local routing table...");gworker=std::thread([w]{try{gcurrent=capture(gcancel);PostMessageW(w,WM_APP+1,0,0);}catch(...){PostMessageW(w,WM_APP+1,1,0);}});}
void save(HWND w){bool raw=checked(gexport);if(raw&&MessageBoxW(w,L"Include private local IP addresses and interface aliases?",L"RouteView",MB_YESNO|MB_ICONWARNING)!=IDYES)return;wchar_t path[32768]{};OPENFILENAMEW f{};f.lStructSize=sizeof f;f.hwndOwner=w;f.lpstrFilter=L"JSON report\0*.json\0\0";f.lpstrFile=path;f.nMaxFile=32768;f.lpstrDefExt=L"json";f.Flags=OFN_OVERWRITEPROMPT|OFN_NOCHANGEDIR;if(GetSaveFileNameW(&f)){Alias a;auto data=gcomp?json(gbaseline,gcurrent,gdiff,raw):json(gcurrent,raw,a);if(!export_new(path,data))MessageBoxW(w,L"Cannot create new file; no overwrite.",L"RouteView",MB_OK|MB_ICONERROR);}}
void open_file(HWND w,bool base){wchar_t path[32768]{};OPENFILENAMEW f{};f.lStructSize=sizeof f;f.hwndOwner=w;f.lpstrFilter=L"Private raw JSON snapshot\0*.json\0\0";f.lpstrFile=path;f.nMaxFile=32768;f.Flags=OFN_FILEMUSTEXIST|OFN_NOCHANGEDIR;if(GetOpenFileNameW(&f)){try{auto s=load(path);if(base){gbaseline=std::move(s);gbhave=true;}else{gcurrent=std::move(s);ghave=true;}gcomp=false;enabled(false);if(ghave)render();else show("Baseline loaded. Capture or load current.");}catch(const std::exception&e){MessageBoxW(w,wide(e.what()).c_str(),L"RouteView",MB_OK|MB_ICONERROR);}}}
LRESULT CALLBACK wnd(HWND w,UINT m,WPARAM wp,LPARAM lp){switch(m){case WM_CREATE:{auto mk=[&](const wchar_t*c,const wchar_t*t,DWORD st,int x,int y,int width,int h,int id=0){auto hnd=CreateWindowExW(0,c,t,WS_CHILD|WS_VISIBLE|st,x,y,width,h,w,(HMENU)(INT_PTR)id,GetModuleHandleW(nullptr),nullptr);SendMessageW(hnd,WM_SETFONT,(WPARAM)GetStockObject(DEFAULT_GUI_FONT),TRUE);return hnd;};mk(L"STATIC",L"ROUTEVIEW 0.2 | Read-only local routing table",0,16,12,700,25);gscan=mk(L"BUTTON",L"Capture now",0,16,45,115,28,10);gstop=mk(L"BUTTON",L"Stop",0,140,45,65,28,11);gbase=mk(L"BUTTON",L"Set baseline",0,215,45,110,28,12);gloadbase=mk(L"BUTTON",L"Load baseline",0,335,45,120,28,13);gloadnow=mk(L"BUTTON",L"Load current",0,465,45,120,28,14);gcompare=mk(L"BUTTON",L"Compare",0,595,45,100,28,15);graw=mk(L"BUTTON",L"Reveal local identifiers",BS_AUTOCHECKBOX,16,84,190,26,16);gdefault=mk(L"BUTTON",L"Default routes only",BS_AUTOCHECKBOX,215,84,165,26,17);gexport=mk(L"BUTTON",L"Raw export",BS_AUTOCHECKBOX,385,84,130,26,18);gsave=mk(L"BUTTON",L"Save JSON",0,525,82,120,28,19);gout=mk(L"EDIT",L"No automatic capture. Redacted view/export by default.",WS_BORDER|ES_MULTILINE|ES_READONLY|WS_VSCROLL|WS_HSCROLL,16,124,810,420,20);enabled(false);return 0;}
 case WM_SIZE:if(gout)MoveWindow(gout,16,124,std::max(100,int(LOWORD(lp))-32),std::max(100,int(HIWORD(lp))-140),TRUE);return 0;
 case WM_COMMAND:switch(LOWORD(wp)){case 10:start(w);break;case 11:gcancel=true;break;case 12:if(ghave&&!gactive){gbaseline=gcurrent;gbhave=true;gcomp=false;enabled(false);show("Baseline set; capture again and compare.\n"+plain(gbaseline,checked(graw),checked(gdefault)));}break;case 13:if(!gactive)open_file(w,true);break;case 14:if(!gactive)open_file(w,false);break;case 15:if(ghave&&gbhave&&!gactive){gdiff=compare(gbaseline,gcurrent);gcomp=true;render();}break;case 16:case 17:if(!gactive)render();break;case 19:if(ghave&&!gactive)save(w);break;}return 0;
 case WM_APP+1:if(gworker.joinable())gworker.join();ghave=!wp;enabled(false);if(wp)show("Capture failed.");else render();return 0;case WM_CLOSE:gcancel=true;if(gworker.joinable())gworker.join();DestroyWindow(w);return 0;case WM_DESTROY:PostQuitMessage(0);return 0;}return DefWindowProcW(w,m,wp,lp);}
int gui(){WNDCLASSW c{};c.lpfnWndProc=wnd;c.hInstance=GetModuleHandleW(nullptr);c.lpszClassName=L"RouteViewNative";c.hCursor=LoadCursorW(nullptr,IDC_ARROW);c.hbrBackground=(HBRUSH)(COLOR_WINDOW+1);if(!RegisterClassW(&c))return 2;HWND w=CreateWindowW(c.lpszClassName,L"RouteView 0.2",WS_OVERLAPPEDWINDOW,CW_USEDEFAULT,CW_USEDEFAULT,880,620,nullptr,nullptr,c.hInstance,nullptr);if(!w)return 2;ShowWindow(w,SW_SHOW);MSG msg;while(GetMessageW(&msg,nullptr,0,0)>0){TranslateMessage(&msg);DispatchMessageW(&msg);}return 0;}
#else
int gui(){std::cerr<<"Native GUI currently Windows only; use CLI.\n";return 2;}
#endif
void check(bool v,const char*m){if(!v)throw std::runtime_error(m);}
void selftest(){check(prefix_ip("192.0.2.123",4,24)=="192.0.2.0","IPv4 prefix");check(prefix_ip("2001:db8::abcd",6,64)=="2001:db8::","IPv6 prefix");check(proc4_addr("010200C0")=="192.0.2.1","proc4 LE");check(proc4_mask("00FFFFFF")==24,"proc mask");bool bad=false;try{proc4_mask("00FF00FF");}catch(...){bad=true;}check(bad,"noncontiguous");std::istringstream f("Iface Destination Gateway Flags RefCnt Use Metric Mask\neth0 00000000 010200C0 0003 0 0 100 00000000\n");std::vector<Route> rows;check(proc4(f,rows)&&rows.size()==1&&rows[0].prefix==0,"proc route");std::istringstream v("00000000000000000000000000000000 00 00000000000000000000000000000000 00 fe800000000000000000000000000001 00000001 00000000 00000000 00000001 eth0\n");check(proc6(v,rows)&&rows.size()==2&&rows[1].gateway=="fe80::1","proc6");Snapshot a{"linux-netlink","complete","2026-01-01T00:00:00Z","IPv4,IPv6",rows};Alias label;auto p=parse(json(a,true,label));check(p.rows.size()==2&&fields(p.rows[0])==fields(rows[0]),"raw roundtrip");Alias hide;auto doc=json(a,false,hide);check(doc.find("192.0.2.1")==std::string::npos&&doc.find("eth0")==std::string::npos&&doc.find("fe80::1")==std::string::npos,"redact");bad=false;try{parse(doc);}catch(...){bad=true;}check(bad,"redacted reload refused");auto b=a;b.rows[0].metric="200";auto d=compare(a,b);check(d.comparable&&d.added.size()==1&&d.removed.size()==1&&d.common==1,"diff");b.status="partial";check(!compare(a,b).comparable,"partial");b=a;b.rows.push_back(a.rows[0]);check(compare(a,b).added.size()==1,"multiplicity");auto both=json(a,b,compare(a,b),false);check(both.find("192.0.2.1")==std::string::npos,"comparison privacy");
#ifdef __linux__
 {alignas(nlmsghdr) unsigned char storage[256]{};auto*h=reinterpret_cast<nlmsghdr*>(storage);h->nlmsg_len=NLMSG_LENGTH(sizeof(rtmsg));h->nlmsg_type=RTM_NEWROUTE;auto*m=reinterpret_cast<rtmsg*>(NLMSG_DATA(h));m->rtm_family=AF_INET;m->rtm_dst_len=0;m->rtm_table=254;m->rtm_type=RTN_UNICAST;auto add=[&](int type,const void*data,size_t len){auto off=NLMSG_ALIGN(h->nlmsg_len);auto*a=reinterpret_cast<rtattr*>(storage+off);a->rta_type=type;a->rta_len=RTA_LENGTH(len);std::memcpy(RTA_DATA(a),data,len);h->nlmsg_len=off+RTA_ALIGN(a->rta_len);};unsigned char gw[4]={192,0,2,1};uint32_t metric=123;add(RTA_GATEWAY,gw,4);add(RTA_PRIORITY,&metric,4);std::vector<Route> local;check(nl_row(h,local)&&local.size()==1&&local[0].gateway=="192.0.2.1"&&local[0].metric=="123","netlink default fixture");m->rtm_src_len=24;check(!nl_row(h,local),"source-specific route explicitly partial");}
 std::cout<<"Self-test passed (16 assertions)\n";
#else
 std::cout<<"Self-test passed (14 assertions)\n";
#endif
}
int run(std::vector<std::string>a){try{if(a.empty()){
#ifdef _WIN32
 return gui();
#else
 a.push_back("--help");
#endif
 }if(a[0]=="--help"){std::cout<<"routeview gui | snapshot [--include-identifiers --export FILE] | compare BEFORE AFTER [--include-identifiers --export FILE] | --self-test\n";return 0;}if(a[0]=="gui"||a[0]=="--gui")return gui();if(a[0]=="--self-test"){selftest();return 0;}bool raw=false;std::string path;size_t start=a[0]=="compare"?3:1;if(a.size()<start)throw std::runtime_error("missing snapshots");for(size_t i=start;i<a.size();++i){if(a[i]=="--include-identifiers")raw=true;else if(i+1<a.size()&&a[i]=="--export")path=a[++i];else throw std::runtime_error("unknown option");}std::string doc;bool ok=false;if(a[0]=="snapshot"){std::atomic<bool>stop{false};auto s=capture(stop);Alias label;doc=json(s,raw,label);ok=s.status=="complete";}else if(a[0]=="compare"){auto x=load(fs::u8path(a[1])),y=load(fs::u8path(a[2]));auto d=compare(x,y);doc=json(x,y,d,raw);ok=d.comparable;}else throw std::runtime_error("unknown command");if(path.empty())std::cout<<doc<<'\n';else if(!export_new(fs::u8path(path),doc))throw std::runtime_error("cannot create new output");return ok?0:1;}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 2;}}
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
