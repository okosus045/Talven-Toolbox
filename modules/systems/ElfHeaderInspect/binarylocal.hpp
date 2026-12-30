#pragma once
#include "lab.hpp"
#ifndef _WIN32
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#endif
using Bytes=vector<unsigned char>;
inline Bytes readLocal(const string&name){namespace fs=filesystem;auto p=fs::u8path(name);if(!p.is_absolute())throw runtime_error("Use an absolute local path");for(const auto& part:p)if(part==".."||part==".")throw runtime_error("Dot path segments not accepted");constexpr size_t cap=16*1024*1024;Bytes b;
#ifdef _WIN32
if(p.root_name().wstring().size()!=2||GetDriveTypeW(p.root_path().c_str())==DRIVE_REMOTE)throw runtime_error("Only local drive paths");for(auto q=p;;q=q.parent_path()){DWORD a=GetFileAttributesW(q.c_str());if(a==INVALID_FILE_ATTRIBUTES||(a&FILE_ATTRIBUTE_REPARSE_POINT))throw runtime_error("Missing or reparse path");if(q==q.root_path())break;}HANDLE h=CreateFileW(p.c_str(),GENERIC_READ,FILE_SHARE_READ,nullptr,OPEN_EXISTING,FILE_FLAG_OPEN_REPARSE_POINT,nullptr);if(h==INVALID_HANDLE_VALUE)throw runtime_error("Read unavailable");struct Guard{HANDLE h;~Guard(){CloseHandle(h);}}guard{h};BY_HANDLE_FILE_INFORMATION info{};LARGE_INTEGER n{};if(GetFileType(h)!=FILE_TYPE_DISK||!GetFileInformationByHandle(h,&info)||(info.dwFileAttributes&(FILE_ATTRIBUTE_REPARSE_POINT|FILE_ATTRIBUTE_DIRECTORY))||!GetFileSizeEx(h,&n)||n.QuadPart<1||n.QuadPart>cap)throw runtime_error("Expected regular file 1 B to 16 MiB");b.resize(size_t(n.QuadPart));DWORD got=0;if(!ReadFile(h,b.data(),DWORD(b.size()),&got,nullptr)||got!=b.size())throw runtime_error("Incomplete read");
#else
int fd=open("/",O_RDONLY|O_DIRECTORY|O_CLOEXEC);if(fd<0)throw runtime_error("Root unavailable");struct Guard{int fd;~Guard(){if(fd>=0)close(fd);}}g{fd};vector<fs::path>parts;for(const auto&x:p.relative_path())parts.push_back(x);if(parts.empty())throw runtime_error("File required");for(size_t i=0;i<parts.size();i++){int next=openat(g.fd,parts[i].c_str(),O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK|(i+1<parts.size()?O_DIRECTORY:0));if(next<0)throw runtime_error("Missing, linked or unreadable path");close(g.fd);g.fd=next;}struct stat st{};if(fstat(g.fd,&st)||!S_ISREG(st.st_mode)||st.st_size<1||st.st_size>ssize_t(cap))throw runtime_error("Expected regular file 1 B to 16 MiB");b.resize(size_t(st.st_size));size_t pos=0;while(pos<b.size()){ssize_t n=read(g.fd,b.data()+pos,b.size()-pos);if(n<=0)throw runtime_error("Incomplete read");pos+=size_t(n);}
#endif
return b;}
inline bool within(const Bytes&b,uint64_t p,uint64_t n){return p<=b.size()&&n<=b.size()-p;}
inline uint64_t field(const Bytes&b,uint64_t p,unsigned n,bool le=true){if(n==0||n>8||!within(b,p,n))throw runtime_error("Truncated header");uint64_t v=0;for(unsigned i=0;i<n;++i)v=(v<<8)|b[size_t(p+(le?n-1-i:i))];return v;}
inline string hexnum(uint64_t n){ostringstream o;o<<"0x"<<hex<<n;return o.str();}
inline void put(Bytes&b,size_t p,uint64_t n,unsigned count,bool le=true){for(unsigned i=0;i<count;i++)b.at(p+(le?i:count-i-1))=static_cast<unsigned char>(n>>(8*i));}
