#pragma once
#include <algorithm>
#include <atomic>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <optional>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
#ifdef _WIN32
#include <windows.h>
#include <commdlg.h>
#include <shlobj.h>
#else
#include <sys/stat.h>
#include <unistd.h>
#include <fcntl.h>
#include <cerrno>
#endif
using namespace std;
namespace fs=std::filesystem;
using U=uint64_t;
struct Meta{U dev,ino,size,links,mtime,ctime;optional<U>allocated;bool dir,link,regular;};
bool same(Meta a,Meta b){return a.dev==b.dev&&a.ino==b.ino&&a.size==b.size&&a.mtime==b.mtime&&a.ctime==b.ctime&&a.regular==b.regular&&!a.link&&!b.link;}
#ifdef _WIN32
wstring wide(const string&s){int n=MultiByteToWideChar(CP_UTF8,0,s.data(),int(s.size()),nullptr,0);if(n<=0)return {};wstring out(n,L'\0');MultiByteToWideChar(CP_UTF8,0,s.data(),int(s.size()),out.data(),n);return out;}
string utf8(const wchar_t*s){int n=WideCharToMultiByte(CP_UTF8,0,s,-1,nullptr,0,nullptr,nullptr);if(n<=0)return {};vector<char>b(n);WideCharToMultiByte(CP_UTF8,0,s,-1,b.data(),n,nullptr,nullptr);return string(b.data());}
U ft(FILETIME f){return (U(f.dwHighDateTime)<<32)|f.dwLowDateTime;}
Meta from_handle(HANDLE h){BY_HANDLE_FILE_INFORMATION b{};if(!GetFileInformationByHandle(h,&b)||GetFileType(h)!=FILE_TYPE_DISK)throw runtime_error("Metadata unavailable");return {b.dwVolumeSerialNumber,(U(b.nFileIndexHigh)<<32)|b.nFileIndexLow,(U(b.nFileSizeHigh)<<32)|b.nFileSizeLow,b.nNumberOfLinks,ft(b.ftLastWriteTime),ft(b.ftCreationTime),{},bool(b.dwFileAttributes&FILE_ATTRIBUTE_DIRECTORY),bool(b.dwFileAttributes&FILE_ATTRIBUTE_REPARSE_POINT),!(b.dwFileAttributes&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT|FILE_ATTRIBUTE_DEVICE))};}
Meta metadata(const fs::path&p){HANDLE h=CreateFileW(p.c_str(),0,FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,nullptr,OPEN_EXISTING,FILE_FLAG_OPEN_REPARSE_POINT|FILE_FLAG_BACKUP_SEMANTICS,nullptr);if(h==INVALID_HANDLE_VALUE)throw runtime_error("Metadata unavailable");try{auto m=from_handle(h);CloseHandle(h);return m;}catch(...){CloseHandle(h);throw;}}
#else
Meta from_stat(const struct stat&s){optional<U>a;if(s.st_blocks>=0&&U(s.st_blocks)<=UINT64_MAX/512)a=U(s.st_blocks)*512;return {U(s.st_dev),U(s.st_ino),s.st_size<0?0:U(s.st_size),U(s.st_nlink),U(s.st_mtim.tv_sec)*1000000000+U(s.st_mtim.tv_nsec),U(s.st_ctim.tv_sec)*1000000000+U(s.st_ctim.tv_nsec),a,S_ISDIR(s.st_mode),S_ISLNK(s.st_mode),S_ISREG(s.st_mode)};}
Meta metadata(const fs::path&p){struct stat s{};if(lstat(p.c_str(),&s))throw runtime_error("Metadata unavailable");return from_stat(s);}
#endif
fs::path validate_root(fs::path p){for(const auto&part:p)if(part=="..")throw runtime_error("Parent traversal in root unsupported");p=fs::absolute(p).lexically_normal();
#ifdef _WIN32
 if(p.native().rfind(L"\\\\",0)==0||GetDriveTypeW(p.root_path().c_str())==DRIVE_REMOTE)throw runtime_error("Select local directory");
#endif
 for(auto q=p;!q.empty();q=q.parent_path()){auto m=metadata(q);if(m.link||!m.dir)throw runtime_error("Select actual directory without links/reparse ancestors");if(q==q.root_path())break;}return p;}
string valid_utf8(const string&s){string out;for(size_t i=0;i<s.size();){unsigned c=(unsigned char)s[i];if(c<128){out+=char(c);i++;continue;}size_t len=c>=0xc2&&c<=0xdf?2:c>=0xe0&&c<=0xef?3:c>=0xf0&&c<=0xf4?4:0;bool ok=len&&i+len<=s.size();if(ok){unsigned b=(unsigned char)s[i+1];if((c==0xe0&&b<0xa0)||(c==0xed&&b>=0xa0)||(c==0xf0&&b<0x90)||(c==0xf4&&b>=0x90))ok=false;for(size_t j=1;j<len;j++)if(((unsigned char)s[i+j]&0xc0)!=0x80)ok=false;}if(ok){out.append(s,i,len);i+=len;}else{out+="\xef\xbf\xbd";i++;}}return out;}
string quote(const string&s){ostringstream out;out<<"\"";for(unsigned char c:valid_utf8(s)){if(c=='"'||c=='\\')out<<'\\'<<char(c);else if(c<32)out<<"\\u"<<hex<<setw(4)<<setfill('0')<<int(c)<<dec;else out<<char(c);}out<<"\"";return out.str();}
string clean_path(string s){for(char&c:s)if((unsigned char)c<32||c==127)c='?';return valid_utf8(s);}
void write_new(const fs::path&p,const string&s){if(s.size()>64*1024*1024)throw runtime_error("Output exceeds 64 MiB limit");
#ifdef _WIN32
 HANDLE h=CreateFileW(p.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);if(h==INVALID_HANDLE_VALUE)throw runtime_error("Cannot create new output");DWORD n=0;BOOL ok=WriteFile(h,s.data(),DWORD(s.size()),&n,nullptr);CloseHandle(h);if(!ok||n!=s.size())throw runtime_error("Partial new report may remain");
#else
 int fd=open(p.c_str(),O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0600);if(fd<0)throw runtime_error("Cannot create new output");size_t n=0;while(n<s.size()){ssize_t z=write(fd,s.data()+n,s.size()-n);if(z<=0){close(fd);throw runtime_error("Partial new report may remain");}n+=size_t(z);}close(fd);
#endif
}
void cancelcheck(atomic<bool>&stop){if(stop)throw runtime_error("Cancelled; sources untouched");}
