#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <filesystem>
#include <fstream>
#include <future>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>
#ifdef _WIN32
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <bcrypt.h>
#include <commdlg.h>
#include <shellapi.h>
#else
#include <arpa/inet.h>
#include <netdb.h>
#include <unistd.h>
#include <fcntl.h>
#include <signal.h>
#include <sys/wait.h>
#endif
#ifdef WITH_TLS
#include <curl/curl.h>
#include <openssl/evp.h>
#include <openssl/pem.h>
#include <openssl/x509.h>
#endif
namespace fs=std::filesystem;
using Clock=std::chrono::steady_clock;
constexpr size_t FILECAP=1024*1024;
struct Endpoint{std::string alias,proto,host;int port=0;};
struct Observation{Endpoint e;std::string dns="not_run",chosen,tls="not_applicable",cert,expiry,http,ssh="not_applicable";std::set<std::string>ips,keys;};
struct Snapshot{std::string utc;std::vector<Observation> rows;};
std::string utc(){std::time_t t=std::time(nullptr);std::tm tm{};
#ifdef _WIN32
 gmtime_s(&tm,&t);
#else
 gmtime_r(&t,&tm);
#endif
 char b[32];std::strftime(b,sizeof b,"%Y-%m-%dT%H:%M:%SZ",&tm);return b;}
std::string trim(std::string s){auto a=s.find_first_not_of(" \t\r\n");if(a==std::string::npos)return {};return s.substr(a,s.find_last_not_of(" \t\r\n")-a+1);}
std::string lower(std::string s){for(char&c:s)if(c>='A'&&c<='Z')c=char(c+32);return s;}
std::string esc(const std::string&s){std::string r="\"";for(unsigned char c:s){if(c=='"'||c=='\\'){r+='\\';r+=char(c);}else if(c<32||c>=127){char b[7];std::snprintf(b,sizeof b,"\\u%04x",c);r+=b;}else r+=char(c);}return r+'"';}
unsigned number(const std::string&s,unsigned max){if(s.empty()||s.size()>8||s.find_first_not_of("0123456789")!=std::string::npos)throw std::runtime_error("invalid integer");auto n=std::stoul(s);if(n>max)throw std::runtime_error("integer limit");return unsigned(n);}
bool parse_ip(const std::string&s,int family,unsigned char*a){
#ifdef _WIN32
 return InetPtonA(family==4?AF_INET:AF_INET6,s.c_str(),a)==1;
#else
 return inet_pton(family==4?AF_INET:AF_INET6,s.c_str(),a)==1;
#endif
}
std::string text_ip(const unsigned char*a,int family){char b[INET6_ADDRSTRLEN]{};
#ifdef _WIN32
 if(!InetNtopA(family==4?AF_INET:AF_INET6,(void*)a,b,sizeof b))return {};
#else
 if(!inet_ntop(family==4?AF_INET:AF_INET6,a,b,sizeof b))return {};
#endif
 return b;}
bool public4(const unsigned char*a){unsigned x=a[0],y=a[1],z=a[2];if(x==0||x==10||x==127||x>=224||x==100&&(y>=64&&y<=127)||x==169&&y==254||x==172&&(y>=16&&y<=31)||x==192&&(y==0&&(z==0||z==2)||y==168||y==88&&z==99)||x==198&&(y==18||y==19||y==51&&z==100)||x==203&&y==0&&z==113)return false;return true;}
bool public6(const unsigned char*a){if((a[0]&0xe0)!=0x20)return false; // only the global unicast 2000::/3 allocation, conservative special-range exclusions
 if(a[0]==0x20&&a[1]==0x01&&((a[2]==0x0d&&a[3]==0xb8)||a[2]<2))return false;
 if(a[0]==0x20&&a[1]==0x02)return false; // 6to4 may embed private addresses
 if(a[0]==0x3f&&a[1]==0xff&&(a[2]&0xf0)==0)return false;return true;}
std::string public_ip(const std::string&s){unsigned char a[16]{};if(parse_ip(s,4,a))return public4(a)?text_ip(a,4):"";if(parse_ip(s,6,a))return public6(a)?text_ip(a,6):"";return {};}
bool literal(const std::string&s){unsigned char a[16]{};return parse_ip(s,4,a)||parse_ip(s,6,a);}
bool alias_ok(const std::string&s){return !s.empty()&&s.size()<=40&&s.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")==std::string::npos;}
std::string host(std::string s){s=lower(trim(s));if(!s.empty()&&s.back()=='.')s.pop_back();if(literal(s)){auto v=public_ip(s);if(v.empty())throw std::runtime_error("non-public literal blocked");return v;}if(s.empty()||s.size()>253||s.find('.')==std::string::npos)throw std::runtime_error("public DNS name or canonical public IP required");size_t start=0;for(size_t i=0;i<=s.size();++i){if(i==s.size()||s[i]=='.'){if(i-start<1||i-start>63||s[start]=='-'||s[i-1]=='-')throw std::runtime_error("invalid hostname");if(i==s.size()&&!(s[start]>='a'&&s[start]<='z'))throw std::runtime_error("ambiguous numeric host refused");start=i+1;}else if(!((s[i]>='a'&&s[i]<='z')||(s[i]>='0'&&s[i]<='9')||s[i]=='-'))throw std::runtime_error("invalid hostname");}return s;}
Endpoint parse_endpoint(const std::string&proto,const std::string&arg){auto eq=arg.find('=');if(eq==std::string::npos)throw std::runtime_error("alias=host required");Endpoint e;e.alias=arg.substr(0,eq);e.proto=proto;if(!alias_ok(e.alias))throw std::runtime_error("invalid alias");auto value=arg.substr(eq+1);if(proto=="dns"){e.host=host(value);return e;}if(proto!="https"&&proto!="ssh")throw std::runtime_error("protocol dns/https/ssh");std::string h,port;if(!value.empty()&&value[0]=='['){auto end=value.find(']');if(end==std::string::npos||end+1>=value.size()||value[end+1]!=':')throw std::runtime_error("IPv6 service host requires [address]:port");h=value.substr(1,end-1);port=value.substr(end+2);}else{auto pos=value.rfind(':');if(pos==std::string::npos||value.find(':')!=pos)throw std::runtime_error("explicit host:port required");h=value.substr(0,pos);port=value.substr(pos+1);}e.host=host(h);e.port=int(number(port,65535));if(!e.port)throw std::runtime_error("invalid port");return e;}
void validate(const std::vector<Endpoint>&es){if(es.empty()||es.size()>12)throw std::runtime_error("select 1..12 endpoints");std::set<std::string> aliases;for(auto&e:es)if(!aliases.insert(e.alias).second)throw std::runtime_error("aliases must be unique");}
struct DnsResult{std::string status;std::set<std::string>ips;};
std::atomic<bool> dns_busy{false};
DnsResult dns(const std::string&h,int sec,std::atomic<bool>&cancel){if(cancel)return {"cancelled",{}};if(literal(h)){auto v=public_ip(h);return v.empty()?DnsResult{"blocked",{}}:DnsResult{"observed",{v}};}bool expected=false;if(!dns_busy.compare_exchange_strong(expected,true))return {"resolver_busy",{}};auto job=std::make_shared<std::promise<DnsResult>>();auto future=job->get_future();try{std::thread([h,job]{DnsResult r{"failed",{}};addrinfo hints{};hints.ai_socktype=SOCK_STREAM;addrinfo*result=nullptr;int code=getaddrinfo(h.c_str(),nullptr,&hints,&result);if(!code){bool blocked=false;size_t count=0;for(auto*p=result;p&&count<128;p=p->ai_next,++count){unsigned char*addr=nullptr;int fam=0;if(p->ai_family==AF_INET&&p->ai_addrlen>=sizeof(sockaddr_in)){fam=4;addr=reinterpret_cast<unsigned char*>(&reinterpret_cast<sockaddr_in*>(p->ai_addr)->sin_addr);}else if(p->ai_family==AF_INET6&&p->ai_addrlen>=sizeof(sockaddr_in6)){fam=6;addr=reinterpret_cast<unsigned char*>(&reinterpret_cast<sockaddr_in6*>(p->ai_addr)->sin6_addr);}if(!addr)continue;auto ip=text_ip(addr,fam);if(public_ip(ip).empty()){blocked=true;continue;}if(r.ips.size()<32)r.ips.insert(ip);}r.status=r.ips.empty()?(blocked?"blocked":"no_address"):"observed";}if(result)freeaddrinfo(result);dns_busy=false;job->set_value(std::move(r));}).detach();}catch(...){dns_busy=false;throw;}auto end=Clock::now()+std::chrono::seconds(sec);while(!cancel&&Clock::now()<end)if(future.wait_for(std::chrono::milliseconds(25))==std::future_status::ready)return future.get();return {cancel?"cancelled":"timeout",{}};}
std::vector<unsigned char> sha256(const std::vector<unsigned char>&b){std::vector<unsigned char>out(32);
#ifdef WITH_TLS
 unsigned n=0;if(EVP_Digest(b.data(),b.size(),out.data(),&n,EVP_sha256(),nullptr)!=1||n!=32)throw std::runtime_error("SHA256 failed");
#elif defined(_WIN32)
 BCRYPT_ALG_HANDLE alg=nullptr;BCRYPT_HASH_HANDLE hash=nullptr;if(BCryptOpenAlgorithmProvider(&alg,BCRYPT_SHA256_ALGORITHM,nullptr,0)<0)throw std::runtime_error("SHA256 unavailable");DWORD size=0,got=0;NTSTATUS st=BCryptGetProperty(alg,BCRYPT_OBJECT_LENGTH,reinterpret_cast<PUCHAR>(&size),sizeof size,&got,0);std::vector<unsigned char>object(st>=0?size:0);if(st>=0)st=BCryptCreateHash(alg,&hash,object.data(),size,nullptr,0,0);if(st>=0)st=BCryptHashData(hash,const_cast<PUCHAR>(b.data()),ULONG(b.size()),0);if(st>=0)st=BCryptFinishHash(hash,out.data(),ULONG(out.size()),0);if(hash)BCryptDestroyHash(hash);BCryptCloseAlgorithmProvider(alg,0);if(st<0)throw std::runtime_error("SHA256 failed");
#endif
 return out;}
std::string hex(const std::vector<unsigned char>&b){std::string o;for(auto c:b){char v[3];std::snprintf(v,sizeof v,"%02x",c);o+=v;}return o;}
const std::string alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
std::string b64(const std::vector<unsigned char>&b){std::string s;unsigned v=0;int bits=0;for(auto c:b){v=(v<<8)|c;bits+=8;while(bits>=6){bits-=6;s+=alphabet[(v>>bits)&63];}}if(bits)s+=alphabet[(v<<(6-bits))&63];return s;}
std::vector<unsigned char> unb64(std::string s){if(s.empty()||s.size()>24000)throw std::runtime_error("key size cap");size_t pad=0;while(!s.empty()&&s.back()=='='){s.pop_back();++pad;}if(pad>2||s.size()%4==1||(pad&&(s.size()+pad)%4))throw std::runtime_error("invalid base64");unsigned v=0;int bits=0;std::vector<unsigned char>o;for(char c:s){auto p=alphabet.find(c);if(p==std::string::npos)throw std::runtime_error("invalid base64");v=(v<<6)|unsigned(p);bits+=6;if(bits>=8){bits-=8;o.push_back((v>>bits)&255);}}if(bits&&(v&((1u<<bits)-1)))throw std::runtime_error("noncanonical base64");return o;}
std::set<std::string> ssh_parse(const std::string&raw){std::set<std::string> out;std::istringstream f(raw);std::string line;while(std::getline(f,line)&&out.size()<16){if(line.empty()||line[0]=='#')continue;std::istringstream s(line);std::string host,type,key;if(!(s>>host>>type>>key))continue;if(type!="ssh-rsa"&&type!="ssh-ed25519"&&type!="ecdsa-sha2-nistp256"&&type!="ecdsa-sha2-nistp384"&&type!="ecdsa-sha2-nistp521")continue;try{auto b=unb64(key);if(b.size()<5)continue;uint32_t n=uint32_t(b[0])<<24|uint32_t(b[1])<<16|uint32_t(b[2])<<8|b[3];if(n!=type.size()||n>b.size()-4||std::string(b.begin()+4,b.begin()+4+n)!=type||b.size()<=4+n)continue;size_t pos=4+n;auto part=[&](){if(pos+4>b.size())throw std::runtime_error("short SSH field");uint32_t len=uint32_t(b[pos])<<24|uint32_t(b[pos+1])<<16|uint32_t(b[pos+2])<<8|b[pos+3];pos+=4;if(!len||len>b.size()-pos||len>8192)throw std::runtime_error("invalid SSH field");std::vector<unsigned char>field(b.begin()+pos,b.begin()+pos+len);pos+=len;return field;};if(type=="ssh-ed25519"){if(part().size()!=32)continue;}else if(type=="ssh-rsa"){part();part();}else{auto curve=part();auto point=part();auto expected=type.substr(11);if(std::string(curve.begin(),curve.end())!=expected||point.empty())continue;}if(pos!=b.size())continue;out.insert(type+":SHA256:"+b64(sha256(b)));}catch(...){}}return out;}

#ifndef _WIN32
struct Query {std::string status,data;};
Query query(const std::vector<std::string>&args,int sec,std::atomic<bool>&cancel){if(cancel)return {"cancelled",{}};int p[2];if(pipe(p)<0)return {"unavailable",{}};std::vector<char*>av;for(auto&s:args)av.push_back(const_cast<char*>(s.c_str()));av.push_back(nullptr);pid_t child=fork();if(child==0){int null=open("/dev/null",O_RDONLY);if(null>=0){dup2(null,STDIN_FILENO);if(null>2)close(null);}close(p[0]);dup2(p[1],STDOUT_FILENO);dup2(p[1],STDERR_FILENO);if(p[1]>2)close(p[1]);execv(av[0],av.data());_exit(127);}close(p[1]);if(child<0){close(p[0]);return {"unavailable",{}};}fcntl(p[0],F_SETFL,fcntl(p[0],F_GETFL)|O_NONBLOCK);auto end=Clock::now()+std::chrono::seconds(sec);std::string out;bool done=false,eof=false;int st=0;while(!cancel&&Clock::now()<end){char b[8192];auto n=read(p[0],b,sizeof b);if(n>0){out.append(b,size_t(n));if(out.size()>1024*1024)break;}else if(n==0)eof=true;if(!done){auto w=waitpid(child,&st,WNOHANG);if(w==child)done=true;else if(w<0){done=true;st=-1;}}if(done&&eof)break;if(n<=0)std::this_thread::sleep_for(std::chrono::milliseconds(20));}close(p[0]);if(!done){kill(child,SIGKILL);waitpid(child,&st,0);}if(cancel)return {"cancelled",{}};if(!done||!eof||out.size()>1024*1024)return {"partial",{}};if(st>=0&&WIFEXITED(st)&&WEXITSTATUS(st)==0)return {"complete",out};if(out.find("Operation not permitted")!=std::string::npos||out.find("Permission denied")!=std::string::npos)return {"permission_denied",{}};return {"unavailable",{}};}
#endif
#ifdef _WIN32
std::string utf8(const wchar_t*s){int n=WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,s,-1,nullptr,0,nullptr,nullptr);if(n<=0)return {};std::string r(n,'\0');WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,s,-1,r.data(),n,nullptr,nullptr);r.pop_back();return r;}
std::wstring wide(const std::string&s){int n=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s.c_str(),-1,nullptr,0);if(n<=0)return {};std::wstring r(n,L'\0');MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s.c_str(),-1,r.data(),n);r.pop_back();return r;}
struct Query{std::string status,data;};
Query windows_keyscan(const std::string&ip,int port,int sec,std::atomic<bool>&cancel){if(cancel)return {"cancelled",{}};wchar_t base[32768]{};auto n=GetSystemDirectoryW(base,32768);if(!n||n>=32768)return {"unavailable",{}};auto path=fs::path(base)/L"OpenSSH"/L"ssh-keyscan.exe";if(!fs::is_regular_file(path))return {"unavailable",{}};std::wstring cmd=L"\""+path.wstring()+L"\" -T "+std::to_wstring(sec)+L" -p "+std::to_wstring(port)+L" -t rsa,ecdsa,ed25519 "+wide(ip);
 SECURITY_ATTRIBUTES sa{sizeof sa,nullptr,TRUE};HANDLE readh=nullptr,writeh=nullptr;if(!CreatePipe(&readh,&writeh,&sa,0))return {"unavailable",{}};SetHandleInformation(readh,HANDLE_FLAG_INHERIT,0);HANDLE in=CreateFileW(L"NUL",GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_WRITE,&sa,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr);if(in==INVALID_HANDLE_VALUE){CloseHandle(readh);CloseHandle(writeh);return {"unavailable",{}};}STARTUPINFOW si{};si.cb=sizeof si;si.dwFlags=STARTF_USESTDHANDLES;si.hStdInput=in;si.hStdOutput=writeh;si.hStdError=writeh;PROCESS_INFORMATION pi{};BOOL ok=CreateProcessW(path.c_str(),cmd.data(),nullptr,nullptr,TRUE,CREATE_NO_WINDOW,nullptr,nullptr,&si,&pi);CloseHandle(in);CloseHandle(writeh);if(!ok){CloseHandle(readh);return {"unavailable",{}};}CloseHandle(pi.hThread);auto end=Clock::now()+std::chrono::seconds(sec+1);std::string out;bool done=false;while(!cancel&&Clock::now()<end){DWORD avail=0;if(!PeekNamedPipe(readh,nullptr,0,nullptr,&avail,nullptr)){done=WaitForSingleObject(pi.hProcess,0)==WAIT_OBJECT_0;break;}if(avail){char b[8192];DWORD got=0;if(!ReadFile(readh,b,std::min<DWORD>(avail,sizeof b),&got,nullptr))break;out.append(b,got);if(out.size()>1024*1024)break;}else if(WaitForSingleObject(pi.hProcess,0)==WAIT_OBJECT_0){done=true;break;}else std::this_thread::sleep_for(std::chrono::milliseconds(25));}if(!done){TerminateProcess(pi.hProcess,1);WaitForSingleObject(pi.hProcess,1000);}DWORD code=1;GetExitCodeProcess(pi.hProcess,&code);CloseHandle(pi.hProcess);CloseHandle(readh);if(cancel)return {"cancelled",{}};if(!done||out.size()>1024*1024)return {"timeout",{}};return {code==0?"complete":"failed",out};}
#endif
std::set<std::string> ssh_expected(const std::string&raw,const std::string&ip,int port){std::istringstream f(raw);std::ostringstream accepted;std::string line,bracket="["+ip+"]:"+std::to_string(port);while(std::getline(f,line)){std::istringstream s(line);std::string token;if(s>>token&&(token==bracket||(port==22&&token==ip)))accepted<<line<<'\n';}return ssh_parse(accepted.str());}
void ssh_probe(Observation&o,int sec,std::atomic<bool>&cancel){if(cancel){o.ssh="cancelled";return;}if(public_ip(o.chosen)!=o.chosen){o.ssh="blocked";return;}Query r;
#ifdef _WIN32
 r=windows_keyscan(o.chosen,o.e.port,sec,cancel);
#else
 std::string bin;for(auto p:{"/usr/bin/ssh-keyscan","/bin/ssh-keyscan"})if(access(p,X_OK)==0){bin=p;break;}if(bin.empty()){o.ssh="unavailable";return;}r=query({bin,"-T",std::to_string(sec),"-p",std::to_string(o.e.port),"-t","rsa,ecdsa,ed25519",o.chosen},sec+1,cancel);
#endif
 if(cancel){o.ssh="cancelled";return;}o.keys=ssh_expected(r.data,o.chosen,o.e.port);o.ssh=!o.keys.empty()?"observed":r.status=="complete"?"no_key_observed":r.status=="partial"?"timeout":r.status;}
#ifdef WITH_TLS
struct CurlContext{std::atomic<bool>*cancel;size_t bytes=0;};
size_t headers(char*,size_t a,size_t b,void*p){auto*c=static_cast<CurlContext*>(p);if(a&&b>65536/a)return 0;size_t n=a*b;if(n>65536-c->bytes)return 0;c->bytes+=n;return n;}
size_t discard(char*,size_t a,size_t b,void*){return a*b;}
int progress(void*p,curl_off_t,curl_off_t,curl_off_t,curl_off_t){return *static_cast<CurlContext*>(p)->cancel?1:0;}
void cert_extract(CURL*curl,Observation&o){curl_certinfo*ci=nullptr;if(curl_easy_getinfo(curl,CURLINFO_CERTINFO,&ci)!=CURLE_OK||!ci||ci->num_of_certs<1||!ci->certinfo)return;for(auto*p=ci->certinfo[0];p;p=p->next){if(!p->data||std::strncmp(p->data,"Cert:",5))continue;std::string pem=p->data+5;if(pem.size()>65536)continue;BIO*bio=BIO_new_mem_buf(pem.data(),int(pem.size()));if(!bio)continue;X509*x=PEM_read_bio_X509(bio,nullptr,nullptr,nullptr);BIO_free(bio);if(!x)continue;int n=i2d_X509(x,nullptr);if(n>0&&n<=65536){std::vector<unsigned char>b(n);auto*ptr=b.data();if(i2d_X509(x,&ptr)==n)o.cert=hex(sha256(b));}std::tm tm{};if(ASN1_TIME_to_tm(X509_get0_notAfter(x),&tm)==1){char d[32];if(std::strftime(d,sizeof d,"%Y-%m-%dT%H:%M:%SZ",&tm))o.expiry=d;}X509_free(x);return;}}
#endif
void https_probe(Observation&o,int sec,std::atomic<bool>&cancel){if(cancel){o.tls="cancelled";return;}if(public_ip(o.chosen)!=o.chosen){o.tls="blocked";return;}
#ifdef WITH_TLS
 CURL*c=curl_easy_init();if(!c){o.tls="unavailable";return;}bool ipv6=o.chosen.find(':')!=std::string::npos;bool literalhost=literal(o.e.host);if(literalhost&&o.e.host!=o.chosen){curl_easy_cleanup(c);o.tls="blocked";return;}std::string url="https://"+(literalhost&&o.e.host.find(':')!=std::string::npos?"["+o.e.host+"]":o.e.host)+":"+std::to_string(o.e.port)+"/";std::string entry=o.e.host+":"+std::to_string(o.e.port)+":"+(ipv6?"["+o.chosen+"]":o.chosen);curl_slist*resolve=nullptr;if(!literalhost){resolve=curl_slist_append(nullptr,entry.c_str());if(!resolve){curl_easy_cleanup(c);o.tls="unavailable";return;}if(curl_easy_setopt(c,CURLOPT_RESOLVE,resolve)!=CURLE_OK){curl_slist_free_all(resolve);curl_easy_cleanup(c);o.tls="unavailable";return;}}
 CurlContext ctx{&cancel};bool configured=true;auto option=[&](CURLoption name,auto value){if(curl_easy_setopt(c,name,value)!=CURLE_OK)configured=false;};option(CURLOPT_URL,url.c_str());option(CURLOPT_NOBODY,1L);option(CURLOPT_FOLLOWLOCATION,0L);option(CURLOPT_PROXY,"");option(CURLOPT_NOPROXY,"*");option(CURLOPT_NETRC,long(CURL_NETRC_IGNORED));option(CURLOPT_SSL_VERIFYPEER,1L);option(CURLOPT_SSL_VERIFYHOST,2L);option(CURLOPT_NOSIGNAL,1L);option(CURLOPT_CONNECTTIMEOUT_MS,long(sec*1000));option(CURLOPT_TIMEOUT_MS,long(sec*1000));option(CURLOPT_HTTP_VERSION,long(CURL_HTTP_VERSION_1_1));option(CURLOPT_CERTINFO,1L);option(CURLOPT_USERAGENT,"ServerPassport/0.2");option(CURLOPT_HEADERFUNCTION,headers);option(CURLOPT_HEADERDATA,&ctx);option(CURLOPT_WRITEFUNCTION,discard);option(CURLOPT_XFERINFOFUNCTION,progress);option(CURLOPT_XFERINFODATA,&ctx);option(CURLOPT_NOPROGRESS,0L);
#if LIBCURL_VERSION_NUM >= 0x075500
 option(CURLOPT_PROTOCOLS_STR,"https");
#else
 option(CURLOPT_PROTOCOLS,long(CURLPROTO_HTTPS));
#endif
 if(!configured){if(resolve)curl_slist_free_all(resolve);curl_easy_cleanup(c);o.tls="backend_unavailable";return;}
 auto code=curl_easy_perform(c);char*actual=nullptr;curl_easy_getinfo(c,CURLINFO_PRIMARY_IP,&actual);bool pinned=actual&&public_ip(actual)==o.chosen;if(!cancel&&code==CURLE_OK&&pinned){o.tls="verified";long status=0;curl_easy_getinfo(c,CURLINFO_RESPONSE_CODE,&status);if(status>=100&&status<=599)o.http=std::to_string(status);try{cert_extract(c,o);}catch(...){}}
 else o.tls=cancel?"cancelled":code==CURLE_PEER_FAILED_VERIFICATION?"certificate_rejected":code==CURLE_OPERATION_TIMEDOUT?"timeout":!pinned&&code==CURLE_OK?"pin_mismatch":"failed";if(resolve)curl_slist_free_all(resolve);curl_easy_cleanup(c);
#else
 // Cross-built Windows package has no TLS dependency: fail closed rather than use an unpinned resolver.
 o.tls="backend_unavailable";
#endif
}
Snapshot capture(const std::vector<Endpoint>&es,int sec,std::atomic<bool>&cancel){validate(es);if(sec<1||sec>15)throw std::runtime_error("timeout 1..15");Snapshot s{utc(),{}};for(auto&e:es){if(cancel)break;Observation o;o.e=e;if(e.proto=="https")o.tls="not_run";if(e.proto=="ssh")o.ssh="not_run";auto d=dns(e.host,sec,cancel);o.dns=d.status;o.ips=d.ips;if(e.proto!="dns"&&!o.ips.empty()&&!cancel){o.chosen=*o.ips.begin();if(e.proto=="https")https_probe(o,sec,cancel);else ssh_probe(o,sec,cancel);}s.rows.push_back(std::move(o));}return s;}
struct Cursor{const std::string&s;size_t p=0;void ws(){while(p<s.size()&&(s[p]==' '||s[p]=='\t'||s[p]=='\n'||s[p]=='\r'))++p;}void take(char c){ws();if(p==s.size()||s[p++]!=c)throw std::runtime_error("invalid snapshot JSON");}bool test(char c){ws();if(p<s.size()&&s[p]==c){++p;return true;}return false;}void literal(const char*t){ws();std::string x=t;if(s.compare(p,x.size(),x))throw std::runtime_error("invalid snapshot");p+=x.size();}
 std::string str(){take('"');std::string r;while(p<s.size()){char c=s[p++];if(c=='"')return r;if(c=='\\'){if(p==s.size())break;c=s[p++];if(c=='"'||c=='\\'||c=='/')r+=c;else if(c=='u'){if(p+4>s.size())break;std::string h=s.substr(p,4);if(h.find_first_not_of("0123456789abcdefABCDEF")!=std::string::npos)throw std::runtime_error("bad escape");unsigned n=std::stoul(h,nullptr,16);p+=4;if(n>=0xd800&&n<=0xdfff)throw std::runtime_error("unsupported surrogate escape");if(n<128)r+=char(n);else if(n<2048){r+=char(0xc0|(n>>6));r+=char(0x80|(n&63));}else{r+=char(0xe0|(n>>12));r+=char(0x80|((n>>6)&63));r+=char(0x80|(n&63));}}else throw std::runtime_error("unsupported escape");}else if(static_cast<unsigned char>(c)<32)throw std::runtime_error("control in JSON");else r+=c;if(r.size()>8192)throw std::runtime_error("field cap");}throw std::runtime_error("unterminated string");}
 void key(const char*k){if(str()!=k)throw std::runtime_error("unexpected key");take(':');}};
std::string join(const std::set<std::string>&v,char sep){std::string out;for(auto&s:v){if(!out.empty())out+=sep;out+=s;}return out;}
std::set<std::string> split(const std::string&s,char sep,size_t cap){std::set<std::string>out;if(s.empty())return out;size_t start=0;while(start<s.size()){auto p=s.find(sep,start);auto v=s.substr(start,p==std::string::npos?s.size()-start:p-start);if(v.empty()||!out.insert(v).second||out.size()>cap)throw std::runtime_error("invalid list");if(p==std::string::npos)break;start=p+1;if(start==s.size())throw std::runtime_error("empty list item");}return out;}
std::vector<std::string> fields(const Observation&o){return {o.e.alias,o.e.proto,o.e.host,std::to_string(o.e.port),o.dns,join(o.ips,','),o.chosen,o.tls,o.cert,o.expiry,o.http,o.ssh,join(o.keys,';')};}
std::string private_json(const Snapshot&s){std::ostringstream o;o<<"{\"schema\":2,\"private\":true,\"captured\":"<<esc(s.utc)<<",\"endpoints\":[";bool comma=false;for(auto&x:s.rows){if(comma)o<<',';comma=true;o<<'[';bool b=false;for(auto&v:fields(x)){if(b)o<<',';b=true;o<<esc(v);}o<<']';}o<<"]}";return o.str();}
std::string public_json(const Snapshot&s){std::ostringstream o;o<<"{\"schema\":2,\"captured\":"<<esc(s.utc)<<",\"endpoints\":[";bool comma=false;int i=0;for(auto&x:s.rows){if(comma)o<<',';comma=true;o<<"{\"endpoint\":\"endpoint-"<<++i<<"\",\"protocol\":"<<esc(x.e.proto)<<",\"dns\":"<<esc(x.dns)<<",\"public_address_count\":"<<x.ips.size()<<",\"sampled_address_present\":"<<(!x.chosen.empty()?"true":"false")<<",\"tls\":"<<esc(x.tls)<<",\"certificate_present\":"<<(!x.cert.empty()?"true":"false")<<",\"expiry_present\":"<<(!x.expiry.empty()?"true":"false")<<",\"http_status\":"<<(x.http.empty()?"null":x.http)<<",\"ssh\":"<<esc(x.ssh)<<",\"ssh_key_count\":"<<x.keys.size()<<'}';}o<<"],\"note\":\"Observed evidence only. SSH keys unauthenticated; verify changed keys independently.\"}";return o.str();}
bool date_shape(const std::string&s){return s.size()==20&&s[4]=='-'&&s[7]=='-'&&s[10]=='T'&&s[13]==':'&&s[16]==':'&&s[19]=='Z'&&s.find_first_not_of("0123456789TZ:-")==std::string::npos;}
bool in(const std::string&s,std::initializer_list<const char*>v){for(auto x:v)if(s==x)return true;return false;}
Snapshot parse(const std::string&raw){if(raw.size()>FILECAP)throw std::runtime_error("snapshot size cap");Cursor c{raw};c.take('{');c.key("schema");c.literal("2");c.take(',');c.key("private");c.literal("true");c.take(',');c.key("captured");Snapshot s;s.utc=c.str();if(!date_shape(s.utc))throw std::runtime_error("invalid timestamp");c.take(',');c.key("endpoints");c.take('[');std::set<std::string>aliases;if(!c.test(']')){do{if(s.rows.size()>=12)throw std::runtime_error("endpoint cap");c.take('[');std::vector<std::string>v;for(int i=0;i<13;++i){if(i)c.take(',');v.push_back(c.str());}c.take(']');Observation o;auto spec=v[0]+"="+v[2];if(v[1]!="dns")spec=v[0]+"="+(v[2].find(':')!=std::string::npos?"["+v[2]+"]":v[2])+":"+v[3];o.e=parse_endpoint(v[1],spec);if(o.e.host!=v[2]||std::to_string(o.e.port)!=v[3]||!aliases.insert(o.e.alias).second)throw std::runtime_error("inconsistent endpoint");o.dns=v[4];o.ips=split(v[5],',',32);for(auto&ip:o.ips)if(public_ip(ip)!=ip)throw std::runtime_error("non-public snapshot IP");o.chosen=v[6];o.tls=v[7];o.cert=v[8];o.expiry=v[9];o.http=v[10];o.ssh=v[11];o.keys=split(v[12],';',16);
 if(!in(o.dns,{"observed","blocked","failed","timeout","cancelled","resolver_busy","no_address"})||(o.dns=="observed")!=!o.ips.empty()||(!o.chosen.empty()&&!o.ips.count(o.chosen)))throw std::runtime_error("invalid DNS evidence");if(!in(o.tls,{"not_applicable","not_run","verified","certificate_rejected","timeout","pin_mismatch","failed","unavailable","backend_unavailable","cancelled","blocked"})||!in(o.ssh,{"not_applicable","not_run","observed","no_key_observed","failed","unavailable","permission_denied","timeout","cancelled","blocked","partial"}))throw std::runtime_error("invalid observation state");
 if((o.e.proto=="https")!=(o.tls!="not_applicable")||(o.e.proto=="ssh")!=(o.ssh!="not_applicable")||(o.e.proto=="dns"&&!o.chosen.empty())||(o.tls=="verified"&&o.chosen.empty())||(o.ssh=="observed"&&o.chosen.empty())||(o.tls!="verified"&&(!o.cert.empty()||!o.expiry.empty()||!o.http.empty()))||(o.ssh=="observed")!=!o.keys.empty())throw std::runtime_error("inconsistent service evidence");
 if(!o.cert.empty()&&(o.cert.size()!=64||o.cert.find_first_not_of("0123456789abcdef")!=std::string::npos))throw std::runtime_error("bad fingerprint");if(!o.expiry.empty()&&!date_shape(o.expiry))throw std::runtime_error("bad expiry");if(!o.http.empty()&&number(o.http,599)<100)throw std::runtime_error("bad HTTP status");for(auto&k:o.keys){auto pos=k.find(":SHA256:");if(pos==std::string::npos||!in(k.substr(0,pos),{"ssh-rsa","ssh-ed25519","ecdsa-sha2-nistp256","ecdsa-sha2-nistp384","ecdsa-sha2-nistp521"})||unb64(k.substr(pos+8)).size()!=32)throw std::runtime_error("bad SSH fingerprint");}s.rows.push_back(std::move(o));}while(c.test(','));c.take(']');}c.take('}');c.ws();if(c.p!=raw.size())throw std::runtime_error("trailing data");return s;}
Snapshot load(const fs::path&p){auto st=fs::symlink_status(p);if(!fs::is_regular_file(st)||fs::is_symlink(st)||fs::file_size(p)>FILECAP)throw std::runtime_error("select small regular private snapshot");
#ifdef _WIN32
 if(GetFileAttributesW(p.c_str())&FILE_ATTRIBUTE_REPARSE_POINT)throw std::runtime_error("reparse file refused");
#endif
 std::ifstream f(p,std::ios::binary);if(!f)throw std::runtime_error("snapshot unavailable");std::string raw(FILECAP+1,'\0');f.read(raw.data(),raw.size());raw.resize(size_t(f.gcount()));return parse(raw);}
struct Change{std::string alias,proto;std::vector<std::string>events;};
std::vector<Change> compare(const Snapshot&a,const Snapshot&b){std::vector<Change>out;std::map<std::string,const Observation*>x,y;for(auto&o:a.rows)x[o.e.alias]=&o;for(auto&o:b.rows)y[o.e.alias]=&o;for(auto&k:x){auto it=y.find(k.first);auto&p=*k.second;Change c{k.first,p.e.proto,{}};if(it==y.end())c.events.push_back("endpoint_removed");else{auto&q=*it->second;if(p.e.proto!=q.e.proto)c.events.push_back("protocol_changed");else{if(p.e.host!=q.e.host||p.e.port!=q.e.port)c.events.push_back("selected_target_changed");if(p.dns!=q.dns)c.events.push_back("dns_status_changed");if(!p.ips.empty()&&!q.ips.empty()&&p.ips!=q.ips)c.events.push_back("public_ip_set_changed");auto field=[&](const std::string&u,const std::string&v,const std::string&name){if(!u.empty()&&!v.empty()&&u!=v)c.events.push_back(name+"_changed");else if(u.empty()!=v.empty())c.events.push_back(name+"_visibility_changed");};field(p.chosen,q.chosen,"sampled_address");if(p.tls!=q.tls)c.events.push_back("tls_status_changed");field(p.cert,q.cert,"certificate");field(p.expiry,q.expiry,"expiry");field(p.http,q.http,"http_status");if(p.ssh!=q.ssh)c.events.push_back("ssh_status_changed");if(!p.keys.empty()&&!q.keys.empty()&&p.keys!=q.keys)c.events.push_back("ssh_key_set_changed_verify_independently");else if(p.keys.empty()!=q.keys.empty())c.events.push_back("ssh_key_visibility_changed");}}if(c.events.empty())c.events.push_back("no_observed_change_not_health_proof");out.push_back(std::move(c));}
 for(auto&k:y)if(!x.count(k.first))out.push_back({k.first,k.second->e.proto,{"endpoint_added"}});return out;}
std::string comparison_json(const Snapshot&a,const Snapshot&b){auto changes=compare(a,b);std::ostringstream o;o<<"{\"schema\":2,\"type\":\"comparison\",\"before\":"<<esc(a.utc)<<",\"after\":"<<esc(b.utc)<<",\"changes\":[";bool comma=false;int i=0;for(auto&c:changes){if(comma)o<<',';comma=true;o<<"{\"endpoint\":\"endpoint-"<<++i<<"\",\"protocol\":"<<esc(c.proto)<<",\"events\":[";bool b=false;for(auto&e:c.events){if(b)o<<',';b=true;o<<esc(e);}o<<"]}";}o<<"],\"note\":\"Changed SSH fingerprint is not identity proof; verify with trusted console/provider before approval. No causal outage claim.\"}";return o.str();}
std::string plain(const Snapshot&s,bool reveal){std::ostringstream o;o<<s.utc<<" | "<<s.rows.size()<<" observed endpoints\n";int i=0;for(auto&x:s.rows){o<<"endpoint-"<<++i<<" "<<x.e.proto;if(reveal)o<<" "<<x.e.alias<<" "<<x.e.host<<":"<<x.e.port;o<<" | DNS "<<x.dns<<" ("<<x.ips.size()<<" public) | TLS "<<x.tls<<" | HTTP "<<(x.http.empty()?"unknown":x.http)<<" | SSH "<<x.ssh<<" ("<<x.keys.size()<<" keys)\n";if(reveal)o<<"  IPs "<<join(x.ips,',')<<" selected "<<x.chosen<<" certificate "<<x.cert<<" expiry "<<x.expiry<<" keys "<<join(x.keys,';')<<'\n';}o<<"SSH keys are unauthenticated observations. Verify changed keys independently.\n";return o.str();}
std::string plain(const Snapshot&a,const Snapshot&b,bool reveal){std::ostringstream o;o<<a.utc<<" -> "<<b.utc<<"\n";int i=0;for(auto&c:compare(a,b)){o<<"endpoint-"<<++i<<" "<<c.proto;if(reveal)o<<" "<<c.alias;o<<": ";for(auto&e:c.events)o<<e<<" ";o<<'\n';}o<<"Changed SSH key? Stop and verify via trusted console/provider, not this observation. No causal outage claim.\n";return o.str();}
bool export_new(const fs::path&p,const std::string&s){
#ifdef _WIN32
 HANDLE h=CreateFileW(p.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);if(h==INVALID_HANDLE_VALUE)return false;DWORD n=0;BOOL ok=WriteFile(h,s.data(),DWORD(s.size()),&n,nullptr);CloseHandle(h);return ok&&n==s.size();
#else
 int fd=open(p.c_str(),O_WRONLY|O_CREAT|O_EXCL,0600);if(fd<0)return false;size_t n=0;while(n<s.size()){auto w=write(fd,s.data()+n,s.size()-n);if(w<=0){close(fd);return false;}n+=size_t(w);}return close(fd)==0;
#endif
}
#ifdef _WIN32
HWND ginput,gtime,gcapture,gstop,gbase,gloadbase,gloadnow,gcompare,gsave,gprivate,gshow,gout;std::atomic<bool>gcancel{false};std::thread gworker;Snapshot gcurrent,gbaseline;bool ghave=false,gbhave=false,gactive=false,gcomp=false;std::string gerror;
std::wstring getText(HWND h){int n=GetWindowTextLengthW(h);std::wstring s(n+1,L'\0');GetWindowTextW(h,s.data(),n+1);s.resize(n);return s;}
void show(std::string s){std::string t;for(char c:s){if(c=='\n')t+='\r';t+=c;}auto w=wide(t);SetWindowTextW(gout,w.c_str());}
bool reveal(){return SendMessageW(gshow,BM_GETCHECK,0,0)==BST_CHECKED;}
void render(){if(ghave)show(gcomp?plain(gbaseline,gcurrent,reveal()):plain(gcurrent,reveal()));}
void enabled(bool on){gactive=on;for(HWND h:{ginput,gtime,gcapture,gloadbase,gloadnow,gshow})EnableWindow(h,!on);EnableWindow(gstop,on);EnableWindow(gbase,!on&&ghave);EnableWindow(gcompare,!on&&ghave&&gbhave);EnableWindow(gsave,!on&&ghave);EnableWindow(gprivate,!on&&ghave&&!gcomp);}
void start(HWND w){if(gactive)return;try{std::istringstream f(utf8(getText(ginput).c_str()));std::string line;std::vector<Endpoint>es;while(std::getline(f,line)){line=trim(line);if(line.empty())continue;std::istringstream s(line);std::string proto,arg,extra;if(!(s>>proto>>arg)||s>>extra)throw std::runtime_error("One line: protocol alias=host[:port]");es.push_back(parse_endpoint(proto,arg));}validate(es);int sec=int(number(utf8(getText(gtime).c_str()),15));if(sec<1)throw std::runtime_error("timeout 1..15");if(MessageBoxW(w,L"Probe only the selected public endpoints you own or are authorized to check? DNS plus selected HTTPS/SSH stages may send normal connection metadata.",L"ServerPassport",MB_YESNO|MB_ICONQUESTION)!=IDYES)return;gcancel=false;gcomp=false;enabled(true);show("Capturing selected public endpoints. No login, trust update or settings changes...");gworker=std::thread([w,es,sec]{try{gcurrent=capture(es,sec,gcancel);PostMessageW(w,WM_APP+1,0,0);}catch(const std::exception&e){gerror=e.what();PostMessageW(w,WM_APP+1,1,0);}});}catch(const std::exception&e){MessageBoxW(w,wide(e.what()).c_str(),L"ServerPassport",MB_OK|MB_ICONERROR);}}
void open_file(HWND w,bool base){wchar_t path[32768]{};OPENFILENAMEW f{};f.lStructSize=sizeof f;f.hwndOwner=w;f.lpstrFilter=L"Private snapshot JSON\0*.json\0\0";f.lpstrFile=path;f.nMaxFile=32768;f.Flags=OFN_FILEMUSTEXIST|OFN_NOCHANGEDIR;if(GetOpenFileNameW(&f)){try{auto s=load(path);if(base){gbaseline=std::move(s);gbhave=true;}else{gcurrent=std::move(s);ghave=true;}gcomp=false;enabled(false);if(ghave)render();else show("Baseline loaded. Capture or load current snapshot.");}catch(const std::exception&e){MessageBoxW(w,wide(e.what()).c_str(),L"ServerPassport",MB_OK|MB_ICONERROR);}}}
void save(HWND w,bool priv){if(priv&&MessageBoxW(w,L"Full private snapshot includes hostnames, public addresses and fingerprints. Keep it private. Save?",L"ServerPassport",MB_YESNO|MB_ICONWARNING)!=IDYES)return;wchar_t path[32768]{};OPENFILENAMEW f{};f.lStructSize=sizeof f;f.hwndOwner=w;f.lpstrFilter=L"JSON\0*.json\0\0";f.lpstrFile=path;f.nMaxFile=32768;f.lpstrDefExt=L"json";f.Flags=OFN_OVERWRITEPROMPT|OFN_NOCHANGEDIR;if(GetSaveFileNameW(&f)){auto data=priv?private_json(gcurrent):gcomp?comparison_json(gbaseline,gcurrent):public_json(gcurrent);if(!export_new(path,data))MessageBoxW(w,L"Cannot create new file; no overwrite.",L"ServerPassport",MB_OK|MB_ICONERROR);}}
LRESULT CALLBACK wnd(HWND w,UINT m,WPARAM wp,LPARAM lp){switch(m){case WM_CREATE:{auto mk=[&](const wchar_t*c,const wchar_t*t,DWORD st,int x,int y,int width,int h,int id=0){auto hnd=CreateWindowExW(0,c,t,WS_CHILD|WS_VISIBLE|st,x,y,width,h,w,(HMENU)(INT_PTR)id,GetModuleHandleW(nullptr),nullptr);SendMessageW(hnd,WM_SETFONT,(WPARAM)GetStockObject(DEFAULT_GUI_FONT),TRUE);return hnd;};mk(L"STATIC",L"SERVERPASSPORT 0.2 | Explicit public endpoint evidence",0,16,12,800,25);mk(L"STATIC",L"One row: dns alias=host  OR  https/ssh alias=host:port (IPv6 brackets)",0,16,40,800,24);ginput=mk(L"EDIT",L"",WS_BORDER|ES_MULTILINE|WS_VSCROLL,16,65,620,92,10);mk(L"STATIC",L"Timeout 1-15s",0,650,66,130,24);gtime=mk(L"EDIT",L"5",WS_BORDER,650,92,70,26,11);gcapture=mk(L"BUTTON",L"Capture",0,16,167,90,28,12);gstop=mk(L"BUTTON",L"Cancel",0,115,167,80,28,13);gbase=mk(L"BUTTON",L"Set baseline",0,205,167,110,28,14);gloadbase=mk(L"BUTTON",L"Load baseline",0,325,167,110,28,15);gloadnow=mk(L"BUTTON",L"Load current",0,445,167,110,28,16);gcompare=mk(L"BUTTON",L"Compare",0,565,167,90,28,17);gshow=mk(L"BUTTON",L"Local private details",BS_AUTOCHECKBOX,16,205,180,26,18);gsave=mk(L"BUTTON",L"Save redacted",0,205,205,130,28,19);gprivate=mk(L"BUTTON",L"Save private snapshot",0,345,205,180,28,20);gout=mk(L"EDIT",L"No automatic probes. Offline comparison requires two private snapshots. SSH fingerprints are unauthenticated.",WS_BORDER|ES_MULTILINE|ES_READONLY|WS_VSCROLL|WS_HSCROLL,16,245,790,315,21);enabled(false);return 0;}
 case WM_SIZE:if(gout)MoveWindow(gout,16,245,std::max(100,int(LOWORD(lp))-32),std::max(100,int(HIWORD(lp))-261),TRUE);return 0;case WM_COMMAND:switch(LOWORD(wp)){case 12:start(w);break;case 13:gcancel=true;break;case 14:if(ghave&&!gactive){gbaseline=gcurrent;gbhave=true;gcomp=false;enabled(false);show("Baseline set. Capture or load current snapshot, then compare.");}break;case 15:if(!gactive)open_file(w,true);break;case 16:if(!gactive)open_file(w,false);break;case 17:if(ghave&&gbhave&&!gactive){gcomp=true;enabled(false);render();}break;case 18:if(!gactive)render();break;case 19:if(ghave&&!gactive)save(w,false);break;case 20:if(ghave&&!gactive&&!gcomp)save(w,true);break;}return 0;
 case WM_APP+1:if(gworker.joinable())gworker.join();ghave=!wp;enabled(false);if(wp)show(gerror);else render();return 0;case WM_CLOSE:gcancel=true;if(gworker.joinable())gworker.join();DestroyWindow(w);return 0;case WM_DESTROY:PostQuitMessage(0);return 0;}return DefWindowProcW(w,m,wp,lp);}
int gui(){WNDCLASSW c{};c.lpfnWndProc=wnd;c.hInstance=GetModuleHandleW(nullptr);c.lpszClassName=L"ServerPassportNative";c.hCursor=LoadCursorW(nullptr,IDC_ARROW);c.hbrBackground=(HBRUSH)(COLOR_WINDOW+1);if(!RegisterClassW(&c))return 2;HWND w=CreateWindowW(c.lpszClassName,L"ServerPassport 0.2",WS_OVERLAPPEDWINDOW,CW_USEDEFAULT,CW_USEDEFAULT,880,640,nullptr,nullptr,c.hInstance,nullptr);if(!w)return 2;ShowWindow(w,SW_SHOW);MSG msg;while(GetMessageW(&msg,nullptr,0,0)>0){TranslateMessage(&msg);DispatchMessageW(&msg);}return 0;}
#else
int gui(){std::cerr<<"Native GUI currently Windows only; use CLI.\n";return 2;}
#endif
std::atomic<bool>cli_stop{false};
#ifdef _WIN32
BOOL WINAPI stop_signal(DWORD type){if(type==CTRL_C_EVENT||type==CTRL_BREAK_EVENT){cli_stop=true;return TRUE;}return FALSE;}
#else
void stop_signal(int){cli_stop=true;}
#endif
void check(bool v,const char*m){if(!v)throw std::runtime_error(m);}
void selftest(){for(auto s:{"0.0.0.0","10.0.0.1","100.64.0.1","127.0.0.1","169.254.1.1","172.16.0.1","192.0.2.1","192.168.1.1","198.18.0.1","224.1.1.1","::1","fc00::1","fec0::1","fe80::1","2001:db8::1","2002:7f00:1::","::ffff:127.0.0.1"})check(public_ip(s).empty(),"private/reserved blocked");check(public_ip("8.8.8.8")=="8.8.8.8"&&!public_ip("2606:4700::1111").empty(),"public literal classification");for(auto s:{"https://bad.example","127.1","0x7f000001","127.0.0.1","user@bad.example","a..example"}){bool bad=false;try{host(s);}catch(...){bad=true;}check(bad,"invalid host");}auto e=parse_endpoint("https","web=example.com:443");check(e.host=="example.com"&&e.port==443,"endpoint");check(parse_endpoint("ssh","node=[2606:4700::1111]:22").port==22,"IPv6 endpoint");std::vector<unsigned char>abc{'a','b','c'};check(hex(sha256(abc))=="ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad","SHA256");std::vector<unsigned char>key={0,0,0,11};std::string typ="ssh-ed25519";key.insert(key.end(),typ.begin(),typ.end());key.insert(key.end(),{0,0,0,32});key.resize(key.size()+32,1);auto row="8.8.8.8 ssh-ed25519 "+b64(key)+"\n";auto keys=ssh_expected(row,"8.8.8.8",22);check(keys.size()==1,"SSH key structural parse");check(ssh_expected(row,"1.1.1.1",22).empty(),"unexpected host ignored");Observation o;o.e=e;o.dns="observed";o.ips={"8.8.8.8"};o.chosen="8.8.8.8";o.tls="verified";o.http="503";o.cert=std::string(64,'a');o.expiry="2027-01-01T00:00:00Z";Snapshot a{"2026-01-01T00:00:00Z",{o}};auto r=parse(private_json(a));check(r.rows.size()==1&&r.rows[0].http=="503","raw roundtrip");auto p=public_json(a);check(p.find("8.8.8.8")==std::string::npos&&p.find("example.com")==std::string::npos&&p.find(std::string(64,'a'))==std::string::npos,"redaction");auto b=a;b.rows[0].chosen="1.1.1.1";b.rows[0].ips={"1.1.1.1"};b.rows[0].cert=std::string(64,'b');auto diff=comparison_json(a,b);check(diff.find("public_ip_set_changed")!=std::string::npos&&diff.find("certificate_changed")!=std::string::npos&&diff.find("8.8.8.8")==std::string::npos,"compare privacy");bool bad=false;try{parse(p);}catch(...){bad=true;}check(bad,"redacted not raw");std::atomic<bool>cancel{true};check(dns("example.com",1,cancel).status=="cancelled","cancel no resolver");std::cout<<"Self-test passed (34 assertions; no network contact)\n";}
int run(std::vector<std::string>a){try{if(a.empty()){
#ifdef _WIN32
 return gui();
#else
 a.push_back("--help");
#endif
 }if(a[0]=="--help"){std::cout<<"serverpassport gui | capture --dns ALIAS=HOST [--https ALIAS=HOST:PORT --ssh ALIAS=HOST:PORT --timeout 1..15 -o PRIVATE.json --json --show-private] | compare BEFORE AFTER [--json --show-private --export FILE] | --self-test\n";return 0;}if(a[0]=="gui"||a[0]=="--gui")return gui();if(a[0]=="--self-test"){selftest();return 0;}bool j=false,reveal=false;std::string path;int sec=5;std::vector<Endpoint>es;size_t pos=a[0]=="compare"?3:1;if(a.size()<pos)throw std::runtime_error("missing snapshots");for(size_t i=pos;i<a.size();++i){if(a[i]=="--json")j=true;else if(a[i]=="--show-private")reveal=true;else if(a[i]=="--lang"&&i+1<a.size()){auto lang=a[++i];if(lang!="en"&&lang!="ru")throw std::runtime_error("language en/ru");}else if(i+1<a.size()&&((a[0]=="capture"&&a[i]=="-o")||(a[0]=="compare"&&a[i]=="--export")))path=a[++i];else if(a[0]=="capture"&&i+1<a.size()&&a[i]=="--timeout")sec=int(number(a[++i],15));else if(a[0]=="capture"&&i+1<a.size()&&(a[i]=="--dns"||a[i]=="--https"||a[i]=="--ssh")){auto proto=a[i].substr(2);es.push_back(parse_endpoint(proto,a[++i]));}else throw std::runtime_error("invalid option");}
 if(a[0]=="compare"){auto x=load(fs::u8path(a[1])),y=load(fs::u8path(a[2]));auto doc=comparison_json(x,y);if(!path.empty()&&!export_new(fs::u8path(path),doc))throw std::runtime_error("cannot create new output");std::cout<<(j?doc:plain(x,y,reveal))<<'\n';return 0;}if(a[0]!="capture")throw std::runtime_error("unknown command");validate(es);
#ifdef _WIN32
 SetConsoleCtrlHandler(stop_signal,TRUE);
#else
 signal(SIGINT,stop_signal);
#endif
 auto s=capture(es,sec,cli_stop);if(!path.empty()&&!export_new(fs::u8path(path),private_json(s)))throw std::runtime_error("cannot create new private snapshot");std::cout<<(j?public_json(s):plain(s,reveal))<<'\n';return cli_stop?130:0;}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 2;}}
int entry(int argc,char**argv){
#ifdef WITH_TLS
 if(curl_global_init(CURL_GLOBAL_DEFAULT)!=CURLE_OK)return 2;
#endif
 std::vector<std::string>a;
#ifdef _WIN32
 WSADATA ws{};if(WSAStartup(MAKEWORD(2,2),&ws)!=0)return 2;int n=0;auto v=CommandLineToArgvW(GetCommandLineW(),&n);if(!v)return 2;for(int i=1;i<n;++i)a.push_back(utf8(v[i]));LocalFree(v);
#else
 for(int i=1;i<argc;++i)a.emplace_back(argv[i]);
#endif
 int code=run(a);
#ifdef WITH_TLS
 if(!dns_busy)curl_global_cleanup();
#endif
 return code;}
#if defined(_WIN32) && defined(DESKTOP_ENTRY)
int WINAPI WinMain(HINSTANCE,HINSTANCE,LPSTR,int){return entry(0,nullptr);}
#else
int main(int argc,char**argv){return entry(argc,argv);}
#endif
