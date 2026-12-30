#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
#ifdef _WIN32
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <wincrypt.h>
#include <bcrypt.h>
#include <commdlg.h>
#include <shellapi.h>
#else
#include <arpa/inet.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/stat.h>
#include <openssl/x509v3.h>
#include <openssl/evp.h>
#include <openssl/bio.h>
#endif
namespace fs=std::filesystem;
constexpr size_t MAX=512*1024;
struct Date{int y,m,d,h=0,min=0,s=0;};
struct Cert{std::string encoding,fingerprint,algorithm,subject,issuer;int bits=0;Date before{},after{};std::vector<std::string>san;};
bool leap(int y){return y%4==0&&(y%100!=0||y%400==0);}
bool valid(Date d){int days[]={31,28,31,30,31,30,31,31,30,31,30,31};return d.y>=1&&d.y<=9999&&d.m>=1&&d.m<=12&&d.d>=1&&d.d<=days[d.m-1]+(d.m==2&&leap(d.y))&&d.h>=0&&d.h<24&&d.min>=0&&d.min<60&&d.s>=0&&d.s<60;}
long long epoch(Date d){if(!valid(d))throw std::runtime_error("invalid UTC date");long long y=d.y-(d.m<=2);long long era=y/400,yoe=y-era*400;long long doy=(153*(d.m+(d.m>2?-3:9))+2)/5+d.d-1;long long doe=yoe*365+yoe/4-yoe/100+doy;return (era*146097+doe-719468)*86400+d.h*3600+d.min*60+d.s;}
Date date_arg(const std::string&s){if(s.size()!=10||s[4]!='-'||s[7]!='-')throw std::runtime_error("date YYYY-MM-DD");for(size_t i=0;i<s.size();++i)if(i!=4&&i!=7&&(s[i]<'0'||s[i]>'9'))throw std::runtime_error("date YYYY-MM-DD");Date d{std::stoi(s.substr(0,4)),std::stoi(s.substr(5,2)),std::stoi(s.substr(8,2))};if(!valid(d))throw std::runtime_error("invalid Gregorian date");return d;}
std::string iso(Date d){char b[32];std::snprintf(b,sizeof b,"%04d-%02d-%02dT%02d:%02d:%02dZ",d.y,d.m,d.d,d.h,d.min,d.s);return b;}
Date now(){std::time_t t=std::time(nullptr);std::tm tm{};
#ifdef _WIN32
 gmtime_s(&tm,&t);
#else
 gmtime_r(&t,&tm);
#endif
 return {tm.tm_year+1900,tm.tm_mon+1,tm.tm_mday,tm.tm_hour,tm.tm_min,tm.tm_sec};}
std::string status(const Cert&c,Date check){auto t=epoch(check);if(t<epoch(c.before))return "not-yet-valid";if(t>epoch(c.after))return "expired";if(epoch(c.after)-t<=30LL*86400)return "expires-within-30-days";return "within-validity-period";}
long long days(const Cert&c,Date check){auto d=epoch(c.after)-epoch(check);return d>=0?d/86400:(d-86399)/86400;}
std::string clean(std::string s,size_t cap=4096){std::string out;for(size_t i=0;i<s.size()&&out.size()<cap;){unsigned char b=s[i];if(b<128){out+=(b<32||b==127)?'?':char(b);++i;continue;}int n=b>=0xc2&&b<=0xdf?2:b>=0xe0&&b<=0xef?3:b>=0xf0&&b<=0xf4?4:0;bool ok=n&&i+size_t(n)<=s.size();if(ok){for(int j=1;j<n;++j)if((static_cast<unsigned char>(s[i+j])&0xc0)!=0x80)ok=false;unsigned char a=s[i+1];if((b==0xe0&&a<0xa0)||(b==0xed&&a>=0xa0)||(b==0xf0&&a<0x90)||(b==0xf4&&a>=0x90))ok=false;}if(!ok){out+='?';++i;}else{if(out.size()+size_t(n)>cap)break;out+=s.substr(i,n);i+=n;}}return out;}
std::string esc(const std::string&s){std::string r="\"";for(unsigned char c:s){if(c=='"'||c=='\\'){r+='\\';r+=char(c);}else if(c<32||c==127){char b[7];std::snprintf(b,sizeof b,"\\u%04x",c);r+=b;}else r+=char(c);}return r+'"';}
bool whitespace(unsigned char c){return c==' '||c=='\t'||c=='\r'||c=='\n';}
std::string trim(std::string s){size_t a=0,b=s.size();while(a<b&&whitespace(s[a]))++a;while(b>a&&whitespace(s[b-1]))--b;return s.substr(a,b-a);}
const std::string alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
std::vector<unsigned char> unb64(std::string s){s.erase(std::remove_if(s.begin(),s.end(),[](unsigned char c){return whitespace(c);}),s.end());if(s.empty()||s.size()%4)throw std::runtime_error("invalid PEM base64");size_t pad=0;while(!s.empty()&&s.back()=='='){s.pop_back();++pad;}if(pad>2||s.size()%4==1)throw std::runtime_error("invalid PEM base64");unsigned v=0;int bits=0;std::vector<unsigned char>out;for(char c:s){auto p=alphabet.find(c);if(p==std::string::npos)throw std::runtime_error("invalid PEM base64");v=(v<<6)|unsigned(p);bits+=6;if(bits>=8){bits-=8;out.push_back((v>>bits)&255);}}if(bits&&(v&((1u<<bits)-1)))throw std::runtime_error("noncanonical PEM base64");return out;}
bool exact_der(const std::vector<unsigned char>&b){if(b.size()<2||b[0]!=0x30)return false;size_t p=2,n=b[1];if(n&128){size_t count=n&127;if(!count||count>sizeof(size_t)||p+count>b.size()||b[p]==0)return false;n=0;for(size_t i=0;i<count;++i){if(n>(MAX>>8))return false;n=(n<<8)|b[p++];}if(n<128)return false;}return n==b.size()-p;}
std::vector<unsigned char> decode(const std::vector<unsigned char>&raw,std::string&encoding){if(raw.empty()||raw.size()>MAX)throw std::runtime_error("certificate input cap 512 KiB");std::string s(raw.begin(),raw.end());s=trim(s);const std::string begin="-----BEGIN CERTIFICATE-----",end="-----END CERTIFICATE-----";std::vector<unsigned char>d;if(s.rfind(begin,0)==0){auto pos=s.find(end,begin.size());if(pos==std::string::npos||pos+end.size()!=s.size())throw std::runtime_error("exactly one PEM certificate required");auto middle=s.substr(begin.size(),pos-begin.size());if(middle.find("-----")!=std::string::npos)throw std::runtime_error("bundle or other PEM block refused");d=unb64(middle);encoding="PEM";}else{if(s.rfind("-----BEGIN",0)==0)throw std::runtime_error("only a certificate, not private keys or bundles");d=raw;encoding="DER";}if(!exact_der(d))throw std::runtime_error("exactly one DER certificate required");return d;}
std::vector<unsigned char> read_file(const fs::path&p){auto path=fs::absolute(p).lexically_normal();std::error_code ec;for(auto a=path.parent_path();!a.empty();){auto st=fs::symlink_status(a,ec);if(ec||fs::is_symlink(st)||!fs::is_directory(st))throw std::runtime_error("ordinary certificate path required");
#ifdef _WIN32
 if(GetFileAttributesW(a.c_str())&FILE_ATTRIBUTE_REPARSE_POINT)throw std::runtime_error("linked ancestor refused");
#endif
 auto b=a.parent_path();if(a==b)break;a=b;}auto st=fs::symlink_status(path,ec);if(ec||!fs::is_regular_file(st)||fs::is_symlink(st)||fs::file_size(path)>MAX)throw std::runtime_error("select small regular certificate file");
#ifdef _WIN32
 HANDLE h=CreateFileW(path.c_str(),GENERIC_READ,FILE_SHARE_READ,nullptr,OPEN_EXISTING,FILE_FLAG_OPEN_REPARSE_POINT,nullptr);if(h==INVALID_HANDLE_VALUE)throw std::runtime_error("cannot read certificate");struct Guard{HANDLE h;~Guard(){CloseHandle(h);}}guard{h};BY_HANDLE_FILE_INFORMATION before{},after{};if(!GetFileInformationByHandle(h,&before)||before.dwFileAttributes&(FILE_ATTRIBUTE_REPARSE_POINT|FILE_ATTRIBUTE_DIRECTORY)||before.nFileSizeHigh||before.nFileSizeLow>MAX||GetFileType(h)!=FILE_TYPE_DISK)throw std::runtime_error("ordinary certificate file required");std::vector<unsigned char>raw(before.nFileSizeLow);DWORD n=0;if(!ReadFile(h,raw.data(),DWORD(raw.size()),&n,nullptr)||n!=raw.size()||!GetFileInformationByHandle(h,&after)||after.nFileSizeLow!=before.nFileSizeLow||CompareFileTime(&after.ftLastWriteTime,&before.ftLastWriteTime))throw std::runtime_error("certificate changed during read");return raw;
#else
 struct stat before{},after{},at{};if(lstat(path.c_str(),&before)||!S_ISREG(before.st_mode)||before.st_size<0||before.st_size>MAX)throw std::runtime_error("ordinary certificate file required");int fd=open(path.c_str(),O_RDONLY|O_NOFOLLOW|O_NONBLOCK);if(fd<0)throw std::runtime_error("cannot read certificate");struct Guard{int fd;~Guard(){close(fd);}}g{fd};if(fstat(fd,&at)||at.st_dev!=before.st_dev||at.st_ino!=before.st_ino||at.st_size!=before.st_size)throw std::runtime_error("certificate identity changed");std::vector<unsigned char>raw(size_t(before.st_size));size_t n=0;while(n<raw.size()){auto r=read(fd,raw.data()+n,raw.size()-n);if(r<=0)throw std::runtime_error("short certificate read");n+=size_t(r);}if(fstat(fd,&after)||after.st_size!=before.st_size||after.st_mtim.tv_sec!=before.st_mtim.tv_sec||after.st_mtim.tv_nsec!=before.st_mtim.tv_nsec||after.st_ctim.tv_sec!=before.st_ctim.tv_sec||after.st_ctim.tv_nsec!=before.st_ctim.tv_nsec)throw std::runtime_error("certificate changed");return raw;
#endif
}
std::string hex(const unsigned char*p,size_t n){std::string o;for(size_t i=0;i<n;++i){char b[3];std::snprintf(b,sizeof b,"%02x",p[i]);o+=b;}return o;}
std::string oid_type(const std::string&s){if(s=="1.2.840.113549.1.1.1"||s=="1.2.840.113549.1.1.10")return "RSA";if(s=="1.2.840.10045.2.1")return "EC";if(s=="1.2.840.10040.4.1")return "DSA";if(s=="1.3.101.112")return "Ed25519";if(s=="1.3.101.113")return "Ed448";return "Unknown";}
#ifdef _WIN32
std::string utf8(const wchar_t*s){if(!s)return {};int n=WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,s,-1,nullptr,0,nullptr,nullptr);if(n<=0||n>16384)return {};std::string r(n,'\0');WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,s,-1,r.data(),n,nullptr,nullptr);r.pop_back();return r;}
std::wstring wide(const std::string&s){int n=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s.c_str(),-1,nullptr,0);if(n<=0)return {};std::wstring r(n,L'\0');MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s.c_str(),-1,r.data(),n);r.pop_back();return r;}
Date file_date(FILETIME f){SYSTEMTIME t{};if(!FileTimeToSystemTime(&f,&t))throw std::runtime_error("invalid validity timestamp");return {t.wYear,t.wMonth,t.wDay,t.wHour,t.wMinute,t.wSecond};}
std::string name(CERT_NAME_BLOB b){auto n=CertNameToStrW(X509_ASN_ENCODING,&b,CERT_X500_NAME_STR,nullptr,0);if(!n||n>4096)return {};std::vector<wchar_t>v(n);if(!CertNameToStrW(X509_ASN_ENCODING,&b,CERT_X500_NAME_STR,v.data(),n))return {};return clean(utf8(v.data()));}
#endif
std::string ip_label(const unsigned char*p,size_t n){char b[INET6_ADDRSTRLEN]{};if(n!=4&&n!=16)return {};
#ifdef _WIN32
 if(!InetNtopA(n==4?AF_INET:AF_INET6,(void*)p,b,sizeof b))return {};
#else
 if(!inet_ntop(n==4?AF_INET:AF_INET6,p,b,sizeof b))return {};
#endif
 return b;}
#ifndef _WIN32
Date asn_time(const ASN1_TIME*t){std::tm tm{};if(!t||ASN1_TIME_to_tm(t,&tm)!=1)throw std::runtime_error("invalid validity timestamp");return {tm.tm_year+1900,tm.tm_mon+1,tm.tm_mday,tm.tm_hour,tm.tm_min,tm.tm_sec};}
std::string name(X509_NAME*n){BIO*b=BIO_new(BIO_s_mem());if(!b)return {};X509_NAME_print_ex(b,n,0,XN_FLAG_RFC2253);char*p=nullptr;long len=BIO_get_mem_data(b,&p);std::string s;if(len>0&&len<=16384)s=clean(std::string(p,size_t(len)));BIO_free(b);return s;}
std::string string_asn(const ASN1_STRING*s){if(!s)return {};auto n=ASN1_STRING_length(s);if(n<0||n>4096)return {};return clean(std::string(reinterpret_cast<const char*>(ASN1_STRING_get0_data(s)),size_t(n)));}
#endif
Cert inspect(const std::vector<unsigned char>&raw){Cert c;auto der=decode(raw,c.encoding);unsigned char hash[32]{};unsigned n=32;
#ifdef _WIN32
 PCCERT_CONTEXT ctx=CertCreateCertificateContext(X509_ASN_ENCODING,der.data(),DWORD(der.size()));if(!ctx)throw std::runtime_error("selected file is not a single X.509 certificate");struct Guard{PCCERT_CONTEXT c;~Guard(){CertFreeCertificateContext(c);}}g{ctx};DWORD size=32;if(!CryptHashCertificate2(BCRYPT_SHA256_ALGORITHM,0,nullptr,der.data(),DWORD(der.size()),hash,&size)||size!=32)throw std::runtime_error("fingerprint unavailable");auto*i=ctx->pCertInfo;c.before=file_date(i->NotBefore);c.after=file_date(i->NotAfter);auto&key=i->SubjectPublicKeyInfo;c.algorithm=oid_type(key.Algorithm.pszObjId?key.Algorithm.pszObjId:"");if(c.algorithm=="Ed25519")c.bits=256;else if(c.algorithm=="Ed448")c.bits=456;else if(c.algorithm!="Unknown")c.bits=int(CertGetPublicKeyLength(X509_ASN_ENCODING,&key));c.subject=name(i->Subject);c.issuer=name(i->Issuer);
 auto ext=CertFindExtension(szOID_SUBJECT_ALT_NAME2,i->cExtension,i->rgExtension);if(ext){CERT_ALT_NAME_INFO*alts=nullptr;DWORD len=0;if(CryptDecodeObjectEx(X509_ASN_ENCODING,X509_ALTERNATE_NAME,ext->Value.pbData,ext->Value.cbData,CRYPT_DECODE_ALLOC_FLAG,nullptr,&alts,&len)&&alts){for(DWORD j=0;j<alts->cAltEntry&&j<128;++j){auto&a=alts->rgAltEntry[j];std::string kind,val;switch(a.dwAltNameChoice){case CERT_ALT_NAME_DNS_NAME:kind="DNS";val=utf8(a.pwszDNSName);break;case CERT_ALT_NAME_RFC822_NAME:kind="email";val=utf8(a.pwszRfc822Name);break;case CERT_ALT_NAME_URL:kind="URI";val=utf8(a.pwszURL);break;case CERT_ALT_NAME_IP_ADDRESS:kind="IP";val=ip_label(a.IPAddress.pbData,a.IPAddress.cbData);break;default:break;}if(!val.empty())c.san.push_back(kind+":"+clean(val,512));}LocalFree(alts);}}
#else
 const unsigned char*p=der.data();X509*x=d2i_X509(nullptr,&p,long(der.size()));if(!x||p!=der.data()+der.size()){if(x)X509_free(x);throw std::runtime_error("selected file is not a single X.509 certificate");}struct Guard{X509*x;~Guard(){X509_free(x);}}g{x};if(EVP_Digest(der.data(),der.size(),hash,&n,EVP_sha256(),nullptr)!=1||n!=32)throw std::runtime_error("fingerprint unavailable");c.before=asn_time(X509_get0_notBefore(x));c.after=asn_time(X509_get0_notAfter(x));auto*key=X509_get0_pubkey(x);if(key){switch(EVP_PKEY_base_id(key)){case EVP_PKEY_RSA:case EVP_PKEY_RSA_PSS:c.algorithm="RSA";break;case EVP_PKEY_EC:c.algorithm="EC";break;case EVP_PKEY_DSA:c.algorithm="DSA";break;case EVP_PKEY_ED25519:c.algorithm="Ed25519";break;case EVP_PKEY_ED448:c.algorithm="Ed448";break;default:c.algorithm="Unknown";}c.bits=c.algorithm=="Ed25519"?256:c.algorithm=="Ed448"?456:c.algorithm=="Unknown"?0:EVP_PKEY_bits(key);}else c.algorithm="Unknown";c.subject=name(X509_get_subject_name(x));c.issuer=name(X509_get_issuer_name(x));auto*alts=static_cast<GENERAL_NAMES*>(X509_get_ext_d2i(x,NID_subject_alt_name,nullptr,nullptr));if(alts){for(int j=0;j<sk_GENERAL_NAME_num(alts)&&j<128;++j){auto*a=sk_GENERAL_NAME_value(alts,j);std::string kind,val;switch(a->type){case GEN_DNS:kind="DNS";val=string_asn(a->d.dNSName);break;case GEN_EMAIL:kind="email";val=string_asn(a->d.rfc822Name);break;case GEN_URI:kind="URI";val=string_asn(a->d.uniformResourceIdentifier);break;case GEN_IPADD:kind="IP";val=ip_label(ASN1_STRING_get0_data(a->d.iPAddress),ASN1_STRING_length(a->d.iPAddress));break;default:break;}if(!val.empty())c.san.push_back(kind+":"+clean(val,512));}GENERAL_NAMES_free(alts);}
#endif
 if(!valid(c.before)||!valid(c.after)||epoch(c.before)>epoch(c.after))throw std::runtime_error("invalid certificate validity interval");c.fingerprint=hex(hash,32);return c;}
std::string json(const Cert&c,Date check,bool reveal){std::ostringstream o;o<<"{\"schema\":2,\"encoding\":"<<esc(c.encoding)<<",\"sha256_fingerprint\":"<<esc(c.fingerprint)<<",\"not_before_utc\":"<<esc(iso(c.before))<<",\"not_after_utc\":"<<esc(iso(c.after))<<",\"checked_utc\":"<<esc(iso(check))<<",\"validity_status\":"<<esc(status(c,check))<<",\"days_remaining_floor\":"<<days(c,check)<<",\"public_key_algorithm\":"<<esc(c.algorithm)<<",\"public_key_bits\":"<<(c.bits>0?std::to_string(c.bits):"null");if(reveal){o<<",\"subject\":"<<esc(c.subject)<<",\"issuer\":"<<esc(c.issuer)<<",\"san\":[";bool comma=false;for(auto&x:c.san){if(comma)o<<',';comma=true;o<<esc(x);}o<<']';}o<<",\"note\":\"Metadata only; not signature, trust, chain, revocation or hostname verification.\"}";return o.str();}
std::string plain(const Cert&c,Date check,bool reveal){std::ostringstream o;o<<c.encoding<<" certificate | "<<status(c,check)<<"\nSHA256: "<<c.fingerprint<<"\nValid from "<<iso(c.before)<<" to "<<iso(c.after)<<"\nChecked "<<iso(check)<<" | remaining days (floor): "<<days(c,check)<<"\nPublic key: "<<c.algorithm<<" "<<(c.bits>0?std::to_string(c.bits):"Unknown")<<" bits\n";if(reveal){o<<"Subject: "<<c.subject<<"\nIssuer: "<<c.issuer<<"\n";for(auto&s:c.san)o<<"SAN "<<s<<'\n';}o<<"No signature/chain/revocation/hostname verification. Dates and fingerprint do not prove trust.\n";return o.str();}
bool export_new(const fs::path&p,const std::string&s){
#ifdef _WIN32
 HANDLE h=CreateFileW(p.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);if(h==INVALID_HANDLE_VALUE)return false;DWORD n=0;BOOL ok=WriteFile(h,s.data(),DWORD(s.size()),&n,nullptr);CloseHandle(h);return ok&&n==s.size();
#else
 int fd=open(p.c_str(),O_WRONLY|O_CREAT|O_EXCL,0600);if(fd<0)return false;size_t n=0;while(n<s.size()){auto w=write(fd,s.data()+n,s.size()-n);if(w<=0){close(fd);return false;}n+=size_t(w);}return close(fd)==0;
#endif
}
#ifdef _WIN32
HWND gfile,gdate,gopen,gcheck,greveal,gcopy,gsave,gout;Cert gc;Date gd;bool ghave=false;
std::wstring getText(HWND h){int n=GetWindowTextLengthW(h);std::wstring s(n+1,L'\0');GetWindowTextW(h,s.data(),n+1);s.resize(n);return s;}
void show(std::string s){std::string t;for(char c:s){if(c=='\n')t+='\r';t+=c;}auto w=wide(t);SetWindowTextW(gout,w.c_str());}
void enabled(){EnableWindow(gcheck,ghave);EnableWindow(greveal,ghave);EnableWindow(gcopy,ghave);EnableWindow(gsave,ghave);}
void render(){if(ghave)show(plain(gc,gd,SendMessageW(greveal,BM_GETCHECK,0,0)==BST_CHECKED));}
void open_cert(HWND w){wchar_t path[32768]{};OPENFILENAMEW f{};f.lStructSize=sizeof f;f.hwndOwner=w;f.lpstrFilter=L"Certificates\0*.crt;*.cer;*.pem;*.der\0All files\0*.*\0\0";f.lpstrFile=path;f.nMaxFile=32768;f.Flags=OFN_FILEMUSTEXIST|OFN_NOCHANGEDIR;if(GetOpenFileNameW(&f)){try{auto c=inspect(read_file(path));gc=std::move(c);gd=date_arg(utf8(getText(gdate).c_str()));ghave=true;SetWindowTextW(gfile,L"Certificate selected (path omitted from report)");SendMessageW(greveal,BM_SETCHECK,BST_UNCHECKED,0);enabled();render();}catch(const std::exception&e){ghave=false;enabled();SetWindowTextW(gfile,L"No certificate loaded");show(e.what());}}}
void check_date(HWND w){if(!ghave)return;try{gd=date_arg(utf8(getText(gdate).c_str()));render();}catch(const std::exception&e){MessageBoxW(w,wide(e.what()).c_str(),L"CertPeek",MB_OK|MB_ICONERROR);}}
void copy(HWND owner){auto text=wide(plain(gc,gd,false));if(!OpenClipboard(owner))return;if(EmptyClipboard()){auto h=GlobalAlloc(GMEM_MOVEABLE,(text.size()+1)*sizeof(wchar_t));if(h){auto p=GlobalLock(h);if(p){std::memcpy(p,text.c_str(),(text.size()+1)*sizeof(wchar_t));GlobalUnlock(h);if(!SetClipboardData(CF_UNICODETEXT,h))GlobalFree(h);}else GlobalFree(h);}}CloseClipboard();}
void save(HWND w){wchar_t path[32768]{};OPENFILENAMEW f{};f.lStructSize=sizeof f;f.hwndOwner=w;f.lpstrFilter=L"Redacted JSON\0*.json\0\0";f.lpstrFile=path;f.nMaxFile=32768;f.lpstrDefExt=L"json";f.Flags=OFN_OVERWRITEPROMPT|OFN_NOCHANGEDIR;if(GetSaveFileNameW(&f)&&!export_new(path,json(gc,gd,false)))MessageBoxW(w,L"Cannot create new file; no overwrite.",L"CertPeek",MB_OK|MB_ICONERROR);}
LRESULT CALLBACK wnd(HWND w,UINT m,WPARAM wp,LPARAM lp){switch(m){case WM_CREATE:{auto mk=[&](const wchar_t*c,const wchar_t*t,DWORD st,int x,int y,int width,int h,int id=0){auto hnd=CreateWindowExW(0,c,t,WS_CHILD|WS_VISIBLE|st,x,y,width,h,w,(HMENU)(INT_PTR)id,GetModuleHandleW(nullptr),nullptr);SendMessageW(hnd,WM_SETFONT,(WPARAM)GetStockObject(DEFAULT_GUI_FONT),TRUE);return hnd;};mk(L"STATIC",L"CERTPEEK 0.2 | Single public X.509 certificate, no private keys",0,16,12,800,25);gopen=mk(L"BUTTON",L"Open certificate",0,16,45,145,28,10);gfile=mk(L"STATIC",L"No certificate selected",0,175,48,560,24);mk(L"STATIC",L"Date (UTC midnight)",0,16,84,140,24);auto date=wide(iso(now()).substr(0,10));gdate=mk(L"EDIT",date.c_str(),WS_BORDER,160,82,125,26,11);gcheck=mk(L"BUTTON",L"Check date",0,295,82,100,28,12);greveal=mk(L"BUTTON",L"Reveal names locally",BS_AUTOCHECKBOX,405,82,175,26,13);gcopy=mk(L"BUTTON",L"Copy redacted",0,16,120,125,28,14);gsave=mk(L"BUTTON",L"Save JSON",0,150,120,110,28,15);gout=mk(L"EDIT",L"Select one public certificate (not a key or bundle). Dates/fingerprint do not establish trust.",WS_BORDER|ES_MULTILINE|ES_READONLY|WS_VSCROLL|WS_HSCROLL,16,160,790,385,16);enabled();return 0;}
 case WM_SIZE:if(gout)MoveWindow(gout,16,160,std::max(100,int(LOWORD(lp))-32),std::max(100,int(HIWORD(lp))-176),TRUE);return 0;case WM_COMMAND:switch(LOWORD(wp)){case 10:open_cert(w);break;case 12:check_date(w);break;case 13:render();break;case 14:if(ghave)copy(w);break;case 15:if(ghave)save(w);break;}return 0;case WM_CLOSE:DestroyWindow(w);return 0;case WM_DESTROY:PostQuitMessage(0);return 0;}return DefWindowProcW(w,m,wp,lp);}
int gui(){WNDCLASSW c{};c.lpfnWndProc=wnd;c.hInstance=GetModuleHandleW(nullptr);c.lpszClassName=L"CertPeekNative";c.hCursor=LoadCursorW(nullptr,IDC_ARROW);c.hbrBackground=(HBRUSH)(COLOR_WINDOW+1);if(!RegisterClassW(&c))return 2;HWND w=CreateWindowW(c.lpszClassName,L"CertPeek 0.2",WS_OVERLAPPEDWINDOW,CW_USEDEFAULT,CW_USEDEFAULT,880,620,nullptr,nullptr,c.hInstance,nullptr);if(!w)return 2;ShowWindow(w,SW_SHOW);MSG msg;while(GetMessageW(&msg,nullptr,0,0)>0){TranslateMessage(&msg);DispatchMessageW(&msg);}return 0;}
#else
int gui(){std::cerr<<"Native GUI currently Windows only; use CLI.\n";return 2;}
#endif
void check(bool v,const char*m){if(!v)throw std::runtime_error(m);}
void selftest(){check(epoch({1970,1,1})==0,"UTC epoch");check(epoch({2000,3,1})-epoch({2000,2,28})==2*86400,"leap");check(!valid({1900,2,29}),"nonleap");check(date_arg("2027-01-01").y==2027,"date parser");for(auto s:{"2025-13-01","20250201","2025-02-29","bad"}){bool bad=false;try{date_arg(s);}catch(...){bad=true;}check(bad,"invalid date");}Cert c;c.before={2025,1,1};c.after={2025,12,31};check(status(c,{2024,12,31})=="not-yet-valid","before");check(status(c,{2025,12,31})=="expires-within-30-days"&&days(c,{2025,12,31})==0,"exact expiry");check(status(c,{2026,1,1})=="expired"&&days(c,{2025,12,31,0,0,1})==-1,"floor");check(status(c,{2025,2,1})=="within-validity-period","within");check(exact_der({0x30,1,0})&&!exact_der({0x30,1,0,0})&&!exact_der({0x30,0x80,0,0}),"exact DER");check(unb64("YQ==")==std::vector<unsigned char>{'a'},"PEM base64");for(std::string s:{"-----BEGIN PRIVATE KEY-----\nAA==\n-----END PRIVATE KEY-----","-----BEGIN CERTIFICATE-----\nMAA=\n-----END CERTIFICATE-----\n-----BEGIN CERTIFICATE-----\nMAA=\n-----END CERTIFICATE-----"}){bool bad=false;try{std::string e;decode(std::vector<unsigned char>(s.begin(),s.end()),e);}catch(...){bad=true;}check(bad,"other PEM/bundle");}c.subject="private-name";c.issuer="private-issuer";c.san={"DNS:private-san"};check(json(c,{2025,1,1},false).find("private")==std::string::npos,"redact");check(json(c,{2025,1,1},true).find("private-san")!=std::string::npos,"local reveal");std::cout<<"Self-test passed (18 assertions)\n";}
int run(std::vector<std::string>a){try{if(a.empty()){
#ifdef _WIN32
 return gui();
#else
 a.push_back("--help");
#endif
 }if(a[0]=="--help"){std::cout<<"certpeek --file CERT [--date YYYY-MM-DD --json --reveal --output FILE] | --gui | --self-test\n";return 0;}if(a[0]=="gui"||a[0]=="--gui")return gui();if(a[0]=="--self-test"){selftest();return 0;}std::string file,out,date;bool j=false,reveal=false;for(size_t i=0;i<a.size();++i){if(a[i]=="--json")j=true;else if(a[i]=="--reveal")reveal=true;else if(i+1<a.size()&&a[i]=="--file")file=a[++i];else if(i+1<a.size()&&a[i]=="--date")date=a[++i];else if(i+1<a.size()&&a[i]=="--output")out=a[++i];else throw std::runtime_error("invalid option");}if(file.empty())throw std::runtime_error("select certificate file");auto d=date.empty()?now():date_arg(date);auto c=inspect(read_file(fs::u8path(file)));if(out.empty())std::cout<<(j?json(c,d,reveal):plain(c,d,reveal))<<'\n';else if(!export_new(fs::u8path(out),json(c,d,false)))throw std::runtime_error("cannot create new output");return 0;}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 2;}}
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
