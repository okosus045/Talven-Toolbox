#include <algorithm>
#include <atomic>
#include <chrono>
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
#include <commdlg.h>
#include <shlobj.h>
#include <shellapi.h>
#else
#include <fcntl.h>
#include <unistd.h>
#include <sys/stat.h>
#endif
namespace fs=std::filesystem;
using U=uint64_t;
struct Cancelled{};
void stop(std::atomic<bool>&c){if(c)throw Cancelled{};}
std::string lower(std::string s){for(char&c:s)if(c>='A'&&c<='Z')c=char(c+32);return s;}
std::string safe_text(std::string s){if(s.size()>240)s.resize(240);for(char&c:s)if(static_cast<unsigned char>(c)<32||static_cast<unsigned char>(c)>=127)c='?';return s;}
std::string esc(const std::string&s){std::string r="\"";for(unsigned char c:s){if(c=='"'||c=='\\'){r+='\\';r+=char(c);}else if(c<32||c>=127){char b[7];std::snprintf(b,sizeof b,"\\u%04x",c);r+=b;}else r+=char(c);}return r+'"';}
bool ordinary_dir(const fs::path&p){std::error_code ec;auto s=fs::symlink_status(p,ec);if(ec||!fs::is_directory(s)||fs::is_symlink(s))return false;
#ifdef _WIN32
 if(GetFileAttributesW(p.c_str())&FILE_ATTRIBUTE_REPARSE_POINT)return false;
#endif
 return true;}
bool ordinary_ancestors(const fs::path&p){auto abs=fs::absolute(p).lexically_normal();for(auto cur=abs.parent_path();!cur.empty();){if(!ordinary_dir(cur))return false;auto next=cur.parent_path();if(next==cur)break;cur=next;}return true;}
struct Reader{
 U size=0;fs::path path;
#ifdef _WIN32
 HANDLE h=INVALID_HANDLE_VALUE;BY_HANDLE_FILE_INFORMATION initial{};
#else
 int fd=-1;struct stat initial{};
#endif
 Reader(const fs::path&p):path(fs::absolute(p).lexically_normal()){
 if(!ordinary_ancestors(path))throw std::runtime_error("linked or unavailable ancestor");
#ifdef _WIN32
 h=CreateFileW(path.c_str(),GENERIC_READ,FILE_SHARE_READ,nullptr,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL|FILE_FLAG_OPEN_REPARSE_POINT,nullptr);if(h==INVALID_HANDLE_VALUE)throw std::runtime_error("file unavailable");if(!GetFileInformationByHandle(h,&initial)||(initial.dwFileAttributes&(FILE_ATTRIBUTE_REPARSE_POINT|FILE_ATTRIBUTE_DIRECTORY))||GetFileType(h)!=FILE_TYPE_DISK){CloseHandle(h);h=INVALID_HANDLE_VALUE;throw std::runtime_error("ordinary file required");}size=(U(initial.nFileSizeHigh)<<32)|initial.nFileSizeLow;
#else
 struct stat before{};if(lstat(path.c_str(),&before)||!S_ISREG(before.st_mode))throw std::runtime_error("ordinary file required");fd=open(path.c_str(),O_RDONLY|O_NOFOLLOW|O_NONBLOCK);if(fd<0)throw std::runtime_error("file unavailable");if(fstat(fd,&initial)||!S_ISREG(initial.st_mode)||initial.st_dev!=before.st_dev||initial.st_ino!=before.st_ino){close(fd);fd=-1;throw std::runtime_error("file identity changed");}size=initial.st_size;
#endif
 if(size<64||size>512*1024*1024){close_file();throw std::runtime_error("PE file size 64 bytes..512 MiB");}}
 Reader(const Reader&)=delete;Reader&operator=(const Reader&)=delete;~Reader(){close_file();}
 void close_file(){
#ifdef _WIN32
 if(h!=INVALID_HANDLE_VALUE){CloseHandle(h);h=INVALID_HANDLE_VALUE;}
#else
 if(fd>=0){close(fd);fd=-1;}
#endif
 }
 std::vector<unsigned char> read(U offset,size_t n){if(n>65536||offset>size||n>size-offset)throw std::runtime_error("file bounds");std::vector<unsigned char>b(n);
#ifdef _WIN32
 LARGE_INTEGER pos{};pos.QuadPart=offset;DWORD got=0;if(!SetFilePointerEx(h,pos,nullptr,FILE_BEGIN)||!ReadFile(h,b.data(),DWORD(n),&got,nullptr)||got!=n)throw std::runtime_error("short file read");
#else
 size_t got=0;while(got<n){auto r=pread(fd,b.data()+got,n-got,off_t(offset+got));if(r<=0)throw std::runtime_error("short file read");got+=size_t(r);}
#endif
 return b;}
 void verify(){
#ifdef _WIN32
 BY_HANDLE_FILE_INFORMATION a{};if(!GetFileInformationByHandle(h,&a)||a.nFileIndexLow!=initial.nFileIndexLow||a.nFileIndexHigh!=initial.nFileIndexHigh||a.dwVolumeSerialNumber!=initial.dwVolumeSerialNumber||a.nFileSizeLow!=initial.nFileSizeLow||a.nFileSizeHigh!=initial.nFileSizeHigh||CompareFileTime(&a.ftLastWriteTime,&initial.ftLastWriteTime))throw std::runtime_error("file changed");
#else
 struct stat a{},b{};if(fstat(fd,&a)||lstat(path.c_str(),&b)||!S_ISREG(b.st_mode)||a.st_dev!=b.st_dev||a.st_ino!=b.st_ino||a.st_size!=initial.st_size||a.st_mtim.tv_sec!=initial.st_mtim.tv_sec||a.st_mtim.tv_nsec!=initial.st_mtim.tv_nsec||a.st_ctim.tv_sec!=initial.st_ctim.tv_sec||a.st_ctim.tv_nsec!=initial.st_ctim.tv_nsec)throw std::runtime_error("file changed");
#endif
 }
};
uint16_t w(const std::vector<unsigned char>&b,size_t p){if(p+2>b.size())throw std::runtime_error("header bounds");return uint16_t(b[p])|uint16_t(b[p+1])<<8;}
uint32_t d(const std::vector<unsigned char>&b,size_t p){return uint32_t(w(b,p))|uint32_t(w(b,p+2))<<16;}
U q(const std::vector<unsigned char>&b,size_t p){return U(d(b,p))|U(d(b,p+4))<<32;}
struct Section{U rva,vsize,raw,rawsize;};
struct PE{std::string basename;uint16_t machine=0,magic=0,subsystem=0;bool dll=false,complete=true;U imagebase=0,headers=0;std::vector<Section>sections;std::set<std::string>imports,delay;std::vector<std::string>notes;};
std::string machine(uint16_t m){switch(m){case 0x14c:return "x86";case 0x8664:return "x64";case 0xaa64:return "ARM64";case 0x1c4:return "ARM";case 0xa641:return "ARM64EC";case 0xa64e:return "ARM64X";default:return "unknown";}}
std::string subsystem(uint16_t m){switch(m){case 1:return "native";case 2:return "Windows GUI";case 3:return "Windows console";case 9:return "Windows CE GUI";case 10:return "EFI application";case 11:return "EFI boot driver";case 12:return "EFI runtime driver";case 13:return "EFI ROM";case 14:return "Xbox";case 16:return "Windows boot application";default:return "unknown";}}
struct Span{U offset,available;};
Span rva(const PE&p,const Reader&f,U address){int candidates=0;Span out{};auto consider=[&](U base,U raw,U span,U backed){if(address>=base&&address-base<span){++candidates;U off=address-base;if(off<backed&&raw<=f.size&&off<=f.size-raw){U pos=raw+off;out={pos,std::min(backed-off,f.size-pos)};}}};consider(0,0,p.headers,p.headers);for(auto&s:p.sections)consider(s.rva,s.raw,std::max(s.vsize,s.rawsize),s.rawsize);if(candidates!=1||!out.available)throw std::runtime_error("ambiguous/unbacked RVA");
 // Stop span at any competing mapping's start.
 for(auto&s:p.sections)if(s.rva>address&&s.rva-address<out.available)out.available=s.rva-address;
 if(p.headers>address)out.available=std::min(out.available,p.headers-address);return out;}
std::vector<unsigned char> read_rva(const PE&p,Reader&f,U address,size_t n){auto s=rva(p,f,address);if(n>s.available)throw std::runtime_error("RVA read crosses mapping");return f.read(s.offset,n);}
std::string name_at(const PE&p,Reader&f,U address){auto s=rva(p,f,address);auto b=f.read(s.offset,size_t(std::min<U>(256,s.available)));auto z=std::find(b.begin(),b.end(),0);if(z==b.end()||z==b.begin())throw std::runtime_error("unterminated name");std::string n(b.begin(),z);if(n=="."||n==".."||n.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-")!=std::string::npos)throw std::runtime_error("not ASCII basename");return lower(n);}
PE inspect(const fs::path&path,std::atomic<bool>&cancel,bool imports=true){stop(cancel);Reader f(path);PE p;p.basename=safe_text(path.filename().u8string());auto dos=f.read(0,64);if(w(dos,0)!=0x5a4d)throw std::runtime_error("not MZ");U pe=d(dos,60);if(pe<64||pe>f.size-24)throw std::runtime_error("invalid PE offset");auto coff=f.read(pe,24);if(d(coff,0)!=0x4550)throw std::runtime_error("missing PE signature");p.machine=w(coff,4);unsigned n=w(coff,6),os=w(coff,20);p.dll=(w(coff,22)&0x2000)!=0;if(n>96||os>4096||os<70)throw std::runtime_error("header cap or invalid");auto opt=f.read(pe+24,os);p.magic=w(opt,0);if(p.magic!=0x10b&&p.magic!=0x20b)throw std::runtime_error("unsupported optional header");p.subsystem=w(opt,68);if(!imports){f.verify();return p;}p.imagebase=p.magic==0x10b?d(opt,28):q(opt,24);p.headers=d(opt,60);if(!p.headers||p.headers>f.size||pe+24+os+U(n)*40>p.headers)throw std::runtime_error("invalid SizeOfHeaders");auto sec=f.read(pe+24+os,n*40);for(unsigned i=0;i<n;++i){auto pos=i*40;Section s{d(sec,pos+12),d(sec,pos+8),d(sec,pos+20),d(sec,pos+16)};if(s.rawsize&&(s.raw>f.size||s.rawsize>f.size-s.raw))throw std::runtime_error("section out of file");if(s.rva+std::max(s.vsize,s.rawsize)>0x100000000ULL)throw std::runtime_error("section overflow");p.sections.push_back(s);}
 size_t countoff=p.magic==0x10b?92:108,diroff=countoff+4;unsigned count=d(opt,countoff);auto table=[&](int index,bool delay){std::string label=delay?"delay":"normal";if(count<=unsigned(index))return;size_t addr=diroff+size_t(index)*8;if(addr+8>opt.size()){p.complete=false;p.notes.push_back(label+"_directory_truncated");return;}U base=d(opt,addr),size=d(opt,addr+4);if(!base&&!size)return;if(!base||!size){p.complete=false;p.notes.push_back(label+"_directory_invalid");return;}size_t step=delay?32:20;bool terminated=false;for(size_t i=0;i<2048&&i*step+step<=size;++i){stop(cancel);try{auto b=read_rva(p,f,base+i*step,step);if(std::all_of(b.begin(),b.end(),[](auto c){return c==0;})){terminated=true;break;}U at=delay?d(b,4):d(b,12);if(delay){auto attrs=d(b,0);if(attrs&~1u)throw std::runtime_error("unknown delay attrs");if(!(attrs&1)){if(at<p.imagebase)throw std::runtime_error("VA underflow");at-=p.imagebase;}}if(!at)throw std::runtime_error("missing name");auto str=name_at(p,f,at);(delay?p.delay:p.imports).insert(str);}catch(const std::exception&){p.complete=false;p.notes.push_back(label+"_malformed_descriptor");break;}}if(!terminated){p.complete=false;p.notes.push_back(label+"_no_terminator_or_cap");}};
 table(1,false);table(13,true);f.verify();return p;}
bool system_like(const std::string&s){if(s.rfind("api-ms-win-",0)==0||s.rfind("ext-ms-win-",0)==0)return true;static const std::set<std::string>known={"kernel32.dll","kernelbase.dll","ntdll.dll","user32.dll","gdi32.dll","advapi32.dll","shell32.dll","ole32.dll","oleaut32.dll","combase.dll","ws2_32.dll","winmm.dll","bcrypt.dll","crypt32.dll","secur32.dll","rpcrt4.dll","shlwapi.dll","msvcrt.dll","ucrtbase.dll","comctl32.dll","dwmapi.dll","dxgi.dll","d3d11.dll","version.dll","setupapi.dll","iphlpapi.dll"};return known.count(s)>0;}
struct Candidate{std::string dll,status;};
std::vector<Candidate> target_check(const PE&p,const fs::path&folder,std::atomic<bool>&cancel){if(!ordinary_dir(folder)||!ordinary_ancestors(folder))throw std::runtime_error("ordinary target directory required");std::set<std::string>names=p.imports;names.insert(p.delay.begin(),p.delay.end());std::map<std::string,std::vector<fs::path>>matches;bool partial=false;size_t scanned=0;std::error_code ec;for(fs::directory_iterator it(folder,ec),end;it!=end;it.increment(ec)){stop(cancel);if(ec||++scanned>20000){partial=true;break;}auto n=lower(it->path().filename().u8string());if(names.count(n)&&matches[n].size()<2)matches[n].push_back(it->path());}if(ec)partial=true;std::vector<Candidate>out;for(auto&n:names){stop(cancel);if(system_like(n)){out.push_back({n,"system_or_api_set_unresolved"});continue;}auto&v=matches[n];if(v.empty()){out.push_back({n,partial?"target_listing_partial":"not_found_in_selected_folder"});continue;}if(v.size()>1){out.push_back({n,"ambiguous_casefold_candidates"});continue;}if(partial){out.push_back({n,"target_listing_partial"});continue;}try{auto x=inspect(v[0],cancel,false);if(!x.dll)out.push_back({n,"candidate_not_dll"});else if(machine(p.machine)=="unknown"||machine(x.machine)=="unknown")out.push_back({n,"candidate_machine_unknown"});else if(p.machine==0xa641||p.machine==0xa64e||x.machine==0xa641||x.machine==0xa64e)out.push_back({n,"hybrid_architecture_unknown"});else out.push_back({n,p.machine==x.machine?"candidate_same_machine":"candidate_different_machine"});}catch(const Cancelled&){throw;}catch(...){out.push_back({n,"candidate_unreadable_or_not_pe"});}}return out;}
struct Report{PE pe;std::vector<Candidate>candidates;};
std::string json(const Report&r){auto&p=r.pe;std::ostringstream o;o<<"{\"schema\":2,\"basename\":"<<esc(p.basename)<<",\"machine\":"<<esc(machine(p.machine))<<",\"machine_code\":"<<p.machine<<",\"format\":"<<esc(p.magic==0x10b?"PE32":"PE32+")<<",\"subsystem\":"<<esc(subsystem(p.subsystem))<<",\"subsystem_code\":"<<p.subsystem<<",\"dll\":"<<(p.dll?"true":"false")<<",\"import_coverage_complete\":"<<(p.complete?"true":"false")<<",\"imports\":[";bool comma=false;for(auto&s:p.imports){if(comma)o<<',';comma=true;o<<esc(s);}o<<"],\"delay_imports\":[";comma=false;for(auto&s:p.delay){if(comma)o<<',';comma=true;o<<esc(s);}o<<"],\"notes\":[";comma=false;for(auto&s:p.notes){if(comma)o<<',';comma=true;o<<esc(s);}o<<"],\"target_candidates\":[";comma=false;for(auto&c:r.candidates){if(comma)o<<',';comma=true;o<<"{\"name\":"<<esc(c.dll)<<",\"status\":"<<esc(c.status)<<'}';}o<<"],\"note\":\"Static metadata only; not Windows loader resolution, compatibility or safety proof.\"}";return o.str();}
std::string plain(const Report&r){auto&p=r.pe;std::ostringstream o;o<<p.basename<<" | "<<machine(p.machine)<<" | "<<(p.magic==0x10b?"PE32":"PE32+")<<" | "<<subsystem(p.subsystem)<<" | "<<(p.dll?"DLL flag":"not DLL flag")<<"\nImport coverage: "<<(p.complete?"complete":"incomplete")<<"\n";for(auto&s:p.imports)o<<"  import "<<s<<'\n';for(auto&s:p.delay)o<<"  delay "<<s<<'\n';for(auto&s:p.notes)o<<"  note "<<s<<'\n';for(auto&c:r.candidates)o<<"  target "<<c.dll<<": "<<c.status<<'\n';o<<"Static evidence only. Windows loader, exports, runtime compatibility and safety not proven.\n";return o.str();}
bool export_new(const fs::path&p,const std::string&s){
#ifdef _WIN32
 HANDLE h=CreateFileW(p.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);if(h==INVALID_HANDLE_VALUE)return false;DWORD n=0;BOOL ok=WriteFile(h,s.data(),DWORD(s.size()),&n,nullptr);CloseHandle(h);return ok&&n==s.size();
#else
 int fd=open(p.c_str(),O_WRONLY|O_CREAT|O_EXCL,0600);if(fd<0)return false;size_t n=0;while(n<s.size()){auto w=write(fd,s.data()+n,s.size()-n);if(w<=0){close(fd);return false;}n+=size_t(w);}return close(fd)==0;
#endif
}
#ifdef _WIN32
std::string utf8(const wchar_t*s){int n=WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,s,-1,nullptr,0,nullptr,nullptr);if(n<=0)return {};std::string r(n,'\0');WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,s,-1,r.data(),n,nullptr,nullptr);r.pop_back();return r;}
std::wstring wide(const std::string&s){int n=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s.c_str(),-1,nullptr,0);if(n<=0)return {};std::wstring r(n,L'\0');MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s.c_str(),-1,r.data(),n);r.pop_back();return r;}
HWND gfile,gtarget,gpick,gfolder,gscan,gstop,gsave,gout;std::atomic<bool>gcancel{false};std::thread gworker;Report greport;bool ghave=false,gactive=false;std::string gerror;
std::wstring getText(HWND h){int n=GetWindowTextLengthW(h);std::wstring s(n+1,L'\0');GetWindowTextW(h,s.data(),n+1);s.resize(n);return s;}
void show(std::string s){std::string t;for(char c:s){if(c=='\n')t+='\r';t+=c;}auto w=wide(t);SetWindowTextW(gout,w.c_str());}
void enabled(bool on){gactive=on;for(HWND h:{gfile,gtarget,gpick,gfolder,gscan})EnableWindow(h,!on);EnableWindow(gstop,on);EnableWindow(gsave,!on&&ghave);}
void pick(HWND w){wchar_t path[32768]{};OPENFILENAMEW f{};f.lStructSize=sizeof f;f.hwndOwner=w;f.lpstrFilter=L"PE image\0*.exe;*.dll;*.sys\0All files\0*.*\0\0";f.lpstrFile=path;f.nMaxFile=32768;f.Flags=OFN_FILEMUSTEXIST|OFN_NOCHANGEDIR;if(GetOpenFileNameW(&f))SetWindowTextW(gfile,path);}
void folder(HWND w){BROWSEINFOW b{};b.hwndOwner=w;b.lpszTitle=L"Select optional target folder (nonrecursive)";b.ulFlags=BIF_RETURNONLYFSDIRS;PIDLIST_ABSOLUTE id=SHBrowseForFolderW(&b);if(id){wchar_t path[MAX_PATH]{};if(SHGetPathFromIDListW(id,path))SetWindowTextW(gtarget,path);CoTaskMemFree(id);}}
void start(HWND w){if(gactive)return;fs::path p=getText(gfile),target=getText(gtarget);if(p.empty()){MessageBoxW(w,L"Select a local PE file.",L"AppCompatDoctor",MB_OK);return;}gcancel=false;ghave=false;enabled(true);show("Inspecting static PE metadata. Never executing the file...");gworker=std::thread([w,p,target]{try{Report r;r.pe=inspect(p,gcancel);if(!target.empty())r.candidates=target_check(r.pe,target,gcancel);greport=std::move(r);PostMessageW(w,WM_APP+1,0,0);}catch(const Cancelled&){PostMessageW(w,WM_APP+1,2,0);}catch(const std::exception&e){gerror=e.what();PostMessageW(w,WM_APP+1,1,0);}});}
void save(HWND w){wchar_t path[32768]{};OPENFILENAMEW f{};f.lStructSize=sizeof f;f.hwndOwner=w;f.lpstrFilter=L"JSON report\0*.json\0\0";f.lpstrFile=path;f.nMaxFile=32768;f.lpstrDefExt=L"json";f.Flags=OFN_OVERWRITEPROMPT|OFN_NOCHANGEDIR;if(GetSaveFileNameW(&f)&&!export_new(path,json(greport)))MessageBoxW(w,L"Cannot create new file; no overwrite.",L"AppCompatDoctor",MB_OK|MB_ICONERROR);}
LRESULT CALLBACK wnd(HWND w,UINT m,WPARAM wp,LPARAM lp){switch(m){case WM_CREATE:{auto mk=[&](const wchar_t*c,const wchar_t*t,DWORD st,int x,int y,int width,int h,int id=0){auto hnd=CreateWindowExW(0,c,t,WS_CHILD|WS_VISIBLE|st,x,y,width,h,w,(HMENU)(INT_PTR)id,GetModuleHandleW(nullptr),nullptr);SendMessageW(hnd,WM_SETFONT,(WPARAM)GetStockObject(DEFAULT_GUI_FONT),TRUE);return hnd;};mk(L"STATIC",L"APPCOMPATDOCTOR 0.2 | Read-only PE metadata, no code execution",0,16,12,800,25);mk(L"STATIC",L"Selected PE",0,16,46,120,24);gfile=mk(L"EDIT",L"",WS_BORDER,140,44,505,26,10);gpick=mk(L"BUTTON",L"Browse",0,655,44,100,26,11);mk(L"STATIC",L"Target (optional)",0,16,80,120,24);gtarget=mk(L"EDIT",L"",WS_BORDER,140,78,505,26,12);gfolder=mk(L"BUTTON",L"Folder",0,655,78,100,26,13);gscan=mk(L"BUTTON",L"Inspect static metadata",0,16,116,190,28,14);gstop=mk(L"BUTTON",L"Cancel",0,215,116,85,28,15);gsave=mk(L"BUTTON",L"Save JSON",0,310,116,110,28,16);gout=mk(L"EDIT",L"Static clues only. Not a loader, compatibility oracle or malware detector.",WS_BORDER|ES_MULTILINE|ES_READONLY|WS_VSCROLL|WS_HSCROLL,16,155,790,390,17);enabled(false);return 0;}
 case WM_SIZE:if(gout)MoveWindow(gout,16,155,std::max(100,int(LOWORD(lp))-32),std::max(100,int(HIWORD(lp))-171),TRUE);return 0;case WM_COMMAND:switch(LOWORD(wp)){case 11:pick(w);break;case 13:folder(w);break;case 14:start(w);break;case 15:gcancel=true;break;case 16:if(ghave&&!gactive)save(w);break;}return 0;
 case WM_APP+1:if(gworker.joinable())gworker.join();ghave=!wp;enabled(false);show(wp==2?"Cancelled.":wp?gerror:plain(greport));return 0;case WM_CLOSE:gcancel=true;if(gworker.joinable())gworker.join();DestroyWindow(w);return 0;case WM_DESTROY:PostQuitMessage(0);return 0;}return DefWindowProcW(w,m,wp,lp);}
int gui(){auto com=CoInitializeEx(nullptr,COINIT_APARTMENTTHREADED);WNDCLASSW c{};c.lpfnWndProc=wnd;c.hInstance=GetModuleHandleW(nullptr);c.lpszClassName=L"AppCompatDoctorNative";c.hCursor=LoadCursorW(nullptr,IDC_ARROW);c.hbrBackground=(HBRUSH)(COLOR_WINDOW+1);if(!RegisterClassW(&c))return 2;HWND w=CreateWindowW(c.lpszClassName,L"AppCompatDoctor 0.2",WS_OVERLAPPEDWINDOW,CW_USEDEFAULT,CW_USEDEFAULT,880,620,nullptr,nullptr,c.hInstance,nullptr);if(!w)return 2;ShowWindow(w,SW_SHOW);MSG msg;while(GetMessageW(&msg,nullptr,0,0)>0){TranslateMessage(&msg);DispatchMessageW(&msg);}if(SUCCEEDED(com))CoUninitialize();return 0;}
#else
int gui(){std::cerr<<"Native GUI currently Windows only; use CLI.\n";return 2;}
#endif
void check(bool v,const char*m){if(!v)throw std::runtime_error(m);}
void put(std::vector<unsigned char>&b,size_t p,U v,int n){for(int i=0;i<n;++i)b[p+i]=static_cast<unsigned char>(v>>(8*i));}
std::vector<unsigned char> fixture(bool dll=false,uint16_t machine=0x8664){std::vector<unsigned char>b(1024);put(b,0,0x5a4d,2);put(b,60,128,4);put(b,128,0x4550,4);put(b,132,machine,2);put(b,134,1,2);put(b,148,240,2);put(b,150,dll?0x2000:0,2);size_t o=152;put(b,o,0x20b,2);put(b,o+24,0x140000000ULL,8);put(b,o+60,512,4);put(b,o+68,3,2);put(b,o+108,16,4);put(b,o+112+8,0x1000,4);put(b,o+112+12,40,4);put(b,o+112+13*8,0x1040,4);put(b,o+112+13*8+4,64,4);size_t sec=o+240;put(b,sec+8,512,4);put(b,sec+12,0x1000,4);put(b,sec+16,512,4);put(b,sec+20,512,4);put(b,512+12,0x1100,4);put(b,512+64,1,4);put(b,512+68,0x1120,4);std::memcpy(&b[512+256],"localdemo.dll",14);std::memcpy(&b[512+288],"delaydemo.dll",14);return b;}
void write_fixture(const fs::path&p,const std::vector<unsigned char>&b){std::ofstream f(p,std::ios::binary);f.write(reinterpret_cast<const char*>(b.data()),b.size());}
void selftest(){auto root=fs::temp_directory_path()/("appcompat-fixture-"+std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));if(!fs::create_directory(root))throw std::runtime_error("temp fixture");try{auto p=root/"sample.bin";auto b=fixture();write_fixture(p,b);std::atomic<bool>c{false};auto r=inspect(p,c);check(r.machine==0x8664&&r.magic==0x20b&&r.subsystem==3,"header");check(r.complete&&r.imports.count("localdemo.dll")&&r.delay.count("delaydemo.dll"),"import/delay");write_fixture(root/"localdemo.dll",fixture(true));auto target=target_check(r,root,c);check(target.size()==2&&target[1].status=="candidate_same_machine"&&target[0].status=="not_found_in_selected_folder","target candidates");write_fixture(root/"localdemo.dll",fixture(true,0x14c));target=target_check(r,root,c);check(target[1].status=="candidate_different_machine","architecture");write_fixture(root/"localdemo.dll",fixture(false));check(target_check(r,root,c)[1].status=="candidate_not_dll","non-DLL");auto malformed=b;put(malformed,512+12,0x1300,4);write_fixture(p,malformed);check(!inspect(p,c).complete,"unbacked RVA");malformed=b;std::fill(malformed.begin()+768,malformed.end(),65);write_fixture(p,malformed);check(!inspect(p,c).complete,"unterminated name");malformed=b;malformed[0]=0;write_fixture(p,malformed);bool bad=false;try{inspect(p,c);}catch(...){bad=true;}check(bad,"invalid MZ");write_fixture(p,b);c=true;bad=false;try{inspect(p,c);}catch(const Cancelled&){bad=true;}check(bad,"cancel");check(json({r,target}).find(root.string())==std::string::npos,"no path");check(system_like("api-ms-win-core-file-l1-1-0.dll"),"API sets unresolved");fs::remove_all(root);}catch(...){fs::remove_all(root);throw;}std::cout<<"Self-test passed (11 assertions; fixtures contain no executable code)\n";}
int run(std::vector<std::string>a){try{if(a.empty()){
#ifdef _WIN32
 return gui();
#else
 a.push_back("--help");
#endif
 }if(a[0]=="--help"){std::cout<<"appcompatdoctor gui | inspect FILE [--target FOLDER --output FILE --json] | --self-test\n";return 0;}if(a[0]=="gui"||a[0]=="--gui")return gui();if(a[0]=="--self-test"){selftest();return 0;}if(a[0]!="inspect"||a.size()<2)throw std::runtime_error("select a PE file");std::string target,out;bool j=false;for(size_t i=2;i<a.size();++i){if(a[i]=="--json")j=true;else if(i+1<a.size()&&a[i]=="--target")target=a[++i];else if(i+1<a.size()&&a[i]=="--output")out=a[++i];else throw std::runtime_error("invalid option");}std::atomic<bool>c{false};Report r;r.pe=inspect(fs::u8path(a[1]),c);if(!target.empty())r.candidates=target_check(r.pe,fs::u8path(target),c);if(out.empty())std::cout<<(j?json(r):plain(r))<<'\n';else if(!export_new(fs::u8path(out),json(r)))throw std::runtime_error("cannot create new output");return r.pe.complete?0:1;}catch(const Cancelled&){return 130;}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 2;}}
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
