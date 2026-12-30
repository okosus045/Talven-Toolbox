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
#include <map>
#include <optional>
#include <set>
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
#include <fcntl.h>
#include <unistd.h>
#include <signal.h>
#include <sys/stat.h>
#include <sys/wait.h>
#endif
namespace fs=std::filesystem;
using Clock=std::chrono::steady_clock;
using U=uint64_t;
struct Cancelled{};
void stop(std::atomic<bool>&c){if(c)throw Cancelled{};}
std::string lower(std::string s){for(char&c:s)if(c>='A'&&c<='Z')c=char(c+32);return s;}
std::string esc(const std::string&s){std::string r="\"";for(unsigned char c:s){if(c=='"'||c=='\\'){r+='\\';r+=char(c);}else if(c<32||c>=127){char b[7];std::snprintf(b,sizeof b,"\\u%04x",c);r+=b;}else r+=char(c);}return r+'"';}
const std::map<std::string,std::string> demuxers={{".mp4","mov"},{".m4v","mov"},{".m4a","mov"},{".mov","mov"},{".3gp","mov"},{".3g2","mov"},{".mkv","matroska"},{".webm","matroska"},{".avi","avi"},{".wav","wav"},{".flac","flac"},{".mp3","mp3"},{".ogg","ogg"},{".oga","ogg"},{".opus","ogg"},{".aac","aac"},{".aiff","aiff"},{".aif","aiff"},{".wma","asf"},{".wmv","asf"},{".flv","flv"},{".ts","mpegts"},{".m2ts","mpegts"}};
bool ordinary(const fs::path&p,bool directory){std::error_code ec;auto st=fs::symlink_status(p,ec);if(ec||fs::is_symlink(st)||(directory?!fs::is_directory(st):!fs::is_regular_file(st)))return false;
#ifdef _WIN32
 auto a=GetFileAttributesW(p.c_str());if(a==INVALID_FILE_ATTRIBUTES||a&FILE_ATTRIBUTE_REPARSE_POINT)return false;
#endif
 return true;}
bool local_path(const fs::path&p){auto s=p.generic_u8string();return s.rfind("//",0)!=0&&s.rfind("\\\\",0)!=0;}
bool ordinary_ancestors(const fs::path&p){auto abs=fs::absolute(p).lexically_normal();for(auto cur=abs.parent_path();!cur.empty();){if(!ordinary(cur,true))return false;auto next=cur.parent_path();if(next==cur)break;cur=next;}return true;}
struct Media{fs::path path;std::string extension,demuxer;U size=0;
#ifdef _WIN32
 HANDLE h=INVALID_HANDLE_VALUE;BY_HANDLE_FILE_INFORMATION initial{};
#else
 int fd=-1;struct stat initial{};
#endif
 Media(const fs::path&p):path(fs::absolute(p).lexically_normal()){extension=lower(path.extension().u8string());auto i=demuxers.find(extension);if(i==demuxers.end())throw std::runtime_error("unsupported extension; playlists and remote inputs refused");demuxer=i->second;if(!local_path(path)||!ordinary(path,false)||!ordinary_ancestors(path))throw std::runtime_error("select ordinary local media file, not link/device/UNC");
#ifdef _WIN32
 h=CreateFileW(path.c_str(),FILE_READ_ATTRIBUTES,FILE_SHARE_READ,nullptr,OPEN_EXISTING,FILE_FLAG_OPEN_REPARSE_POINT,nullptr);if(h==INVALID_HANDLE_VALUE)throw std::runtime_error("media metadata unavailable");if(!GetFileInformationByHandle(h,&initial)||initial.dwFileAttributes&(FILE_ATTRIBUTE_REPARSE_POINT|FILE_ATTRIBUTE_DIRECTORY)||GetFileType(h)!=FILE_TYPE_DISK){CloseHandle(h);h=INVALID_HANDLE_VALUE;throw std::runtime_error("ordinary file required");}size=(U(initial.nFileSizeHigh)<<32)|initial.nFileSizeLow;
#else
 struct stat before{};if(lstat(path.c_str(),&before)||!S_ISREG(before.st_mode))throw std::runtime_error("ordinary file required");fd=open(path.c_str(),O_RDONLY|O_NOFOLLOW|O_NONBLOCK);if(fd<0)throw std::runtime_error("media unavailable");if(fstat(fd,&initial)||!S_ISREG(initial.st_mode)||initial.st_dev!=before.st_dev||initial.st_ino!=before.st_ino){close(fd);fd=-1;throw std::runtime_error("file identity changed");}size=initial.st_size;
#endif
 }
 Media(const Media&)=delete;~Media(){
#ifdef _WIN32
 if(h!=INVALID_HANDLE_VALUE)CloseHandle(h);
#else
 if(fd>=0)close(fd);
#endif
 }
 std::string input()const{
#ifdef _WIN32
 return path.u8string();
#elif defined(__linux__)
 return "/proc/self/fd/"+std::to_string(fd);
#else
 throw std::runtime_error("descriptor-pinned media input unavailable on this platform");
#endif
 }
 void verify(){
#ifdef _WIN32
 BY_HANDLE_FILE_INFORMATION a{};if(!GetFileInformationByHandle(h,&a)||a.nFileIndexLow!=initial.nFileIndexLow||a.nFileIndexHigh!=initial.nFileIndexHigh||a.dwVolumeSerialNumber!=initial.dwVolumeSerialNumber||a.nFileSizeLow!=initial.nFileSizeLow||a.nFileSizeHigh!=initial.nFileSizeHigh||CompareFileTime(&a.ftLastWriteTime,&initial.ftLastWriteTime))throw std::runtime_error("media changed during inspection");
#else
 struct stat a{},b{};if(fstat(fd,&a)||lstat(path.c_str(),&b)||!S_ISREG(b.st_mode)||a.st_dev!=b.st_dev||a.st_ino!=b.st_ino||a.st_size!=initial.st_size||a.st_mtim.tv_sec!=initial.st_mtim.tv_sec||a.st_mtim.tv_nsec!=initial.st_mtim.tv_nsec||a.st_ctim.tv_sec!=initial.st_ctim.tv_sec||a.st_ctim.tv_nsec!=initial.st_ctim.tv_nsec)throw std::runtime_error("media changed during inspection");
#endif
 }
};
fs::path tool(const Media&m,const fs::path&explicit_path){std::vector<fs::path> choices;if(!explicit_path.empty()){if(!explicit_path.is_absolute())throw std::runtime_error("FFprobe path must be absolute");choices.push_back(explicit_path);}else{
#ifdef _WIN32
 wchar_t base[32768]{};auto n=GetSystemDirectoryW(base,32768);if(n&&n<32768)choices.push_back(fs::path(base)/L"ffprobe.exe");
#else
 choices={"/usr/bin/ffprobe","/usr/local/bin/ffprobe"};
#endif
 }for(auto&p:choices){auto absolute=p.lexically_normal();
#ifdef _WIN32
 if(lower(absolute.filename().u8string())!="ffprobe.exe")continue;
#else
 if(absolute.filename()!="ffprobe"||access(absolute.c_str(),X_OK)!=0)continue;
#endif
 if(!local_path(absolute)||!ordinary(absolute,false)||!ordinary_ancestors(absolute))continue;std::error_code ec;auto dir=fs::canonical(absolute.parent_path(),ec);if(ec)continue;auto media_dir=fs::canonical(m.path.parent_path(),ec);if(ec)continue;auto cwd=fs::canonical(fs::current_path(),ec);if(ec||fs::equivalent(dir,media_dir,ec)||ec||fs::equivalent(dir,cwd,ec)||ec)continue;return absolute;}throw std::runtime_error("Trusted FFprobe not found. Choose an absolute trusted ffprobe path outside current/media directory.");}
std::vector<std::string> command(const Media&m,const fs::path&probe,bool packets){std::vector<std::string>a={probe.u8string(),"-v","error","-max_alloc","67108864","-max_streams","128","-protocol_whitelist","file","-format_whitelist",m.demuxer,"-probesize","5000000","-analyzeduration","3000000","-f",m.demuxer};if(m.demuxer=="mov")a.insert(a.end(),{"-enable_drefs","0","-use_absolute_path","0"});if(packets)a.push_back("-count_packets");a.insert(a.end(),{"-show_entries","format=format_name,duration,size,bit_rate,start_time:stream=index,codec_type,codec_name,profile,width,height,pix_fmt,color_space,color_transfer,color_primaries,r_frame_rate,avg_frame_rate,duration,sample_rate,channels,channel_layout,bit_rate,nb_frames,field_order,nb_read_packets:stream_side_data=rotation:stream_tags=rotate","-of","flat","-i",m.input()});return a;}
struct Query{int code=-1;std::string out;bool diagnostics=false;};
#ifdef _WIN32
std::string utf8(const wchar_t*s){int n=WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,s,-1,nullptr,0,nullptr,nullptr);if(n<=0)return {};std::string r(n,'\0');WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,s,-1,r.data(),n,nullptr,nullptr);r.pop_back();return r;}
std::wstring wide(const std::string&s){int n=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s.c_str(),-1,nullptr,0);if(n<=0)return {};std::wstring r(n,L'\0');MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s.c_str(),-1,r.data(),n);r.pop_back();return r;}
std::wstring quote_arg(const std::wstring&s){std::wstring out=L"\"";size_t sl=0;for(auto c:s){if(c==L'\\'){++sl;continue;}if(c==L'"'){out.append(sl*2+1,L'\\');out+=c;}else{out.append(sl,L'\\');out+=c;}sl=0;}out.append(sl*2,L'\\');out+=L'"';return out;}
Query bounded(const std::vector<std::string>&args,int sec,std::atomic<bool>&cancel){stop(cancel);SECURITY_ATTRIBUTES sa{sizeof sa,nullptr,TRUE};HANDLE ro=nullptr,wo=nullptr,re=nullptr,we=nullptr;if(!CreatePipe(&ro,&wo,&sa,0))throw std::runtime_error("pipe creation failed");if(!CreatePipe(&re,&we,&sa,0)){CloseHandle(ro);CloseHandle(wo);throw std::runtime_error("pipe creation failed");}SetHandleInformation(ro,HANDLE_FLAG_INHERIT,0);SetHandleInformation(re,HANDLE_FLAG_INHERIT,0);HANDLE in=CreateFileW(L"NUL",GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_WRITE,&sa,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr);if(in==INVALID_HANDLE_VALUE){for(auto h:{ro,wo,re,we})CloseHandle(h);throw std::runtime_error("stdin unavailable");}std::wstring cmd;for(auto&s:args){if(!cmd.empty())cmd+=L' ';cmd+=quote_arg(wide(s));}STARTUPINFOW si{};si.cb=sizeof si;si.dwFlags=STARTF_USESTDHANDLES;si.hStdInput=in;si.hStdOutput=wo;si.hStdError=we;PROCESS_INFORMATION pi{};auto exe=wide(args[0]);BOOL ok=CreateProcessW(exe.c_str(),cmd.data(),nullptr,nullptr,TRUE,CREATE_NO_WINDOW,nullptr,nullptr,&si,&pi);CloseHandle(in);CloseHandle(wo);CloseHandle(we);if(!ok){CloseHandle(ro);CloseHandle(re);throw std::runtime_error("FFprobe launch failed");}CloseHandle(pi.hThread);Query q;size_t errors=0;bool oe=false,ee=false,done=false,overflow=false;auto end=Clock::now()+std::chrono::seconds(sec);
 auto drain=[&](HANDLE h,bool&ended,bool stdout_pipe){DWORD avail=0;if(!PeekNamedPipe(h,nullptr,0,nullptr,&avail,nullptr)){ended=true;return;}if(!avail)return;char b[8192];DWORD n=0;if(!ReadFile(h,b,std::min<DWORD>(avail,sizeof b),&n,nullptr)){ended=true;return;}if(stdout_pipe){if(q.out.size()+n>2*1024*1024)overflow=true;else q.out.append(b,n);}else{errors+=n;if(errors>256*1024)overflow=true;}};
 while(!cancel&&Clock::now()<end&&!overflow){drain(ro,oe,true);drain(re,ee,false);done=WaitForSingleObject(pi.hProcess,0)==WAIT_OBJECT_0;if(done&&oe&&ee)break;std::this_thread::sleep_for(std::chrono::milliseconds(15));}if(!done){TerminateProcess(pi.hProcess,1);WaitForSingleObject(pi.hProcess,1000);}DWORD code=1;GetExitCodeProcess(pi.hProcess,&code);CloseHandle(pi.hProcess);CloseHandle(ro);CloseHandle(re);stop(cancel);if(overflow)throw std::runtime_error("FFprobe output cap");if(!done||!oe||!ee)throw std::runtime_error("FFprobe timeout/incomplete output");q.code=int(code);q.diagnostics=errors>0;return q;}
#else
Query bounded(const std::vector<std::string>&args,int sec,std::atomic<bool>&cancel){stop(cancel);int o[2],e[2];if(pipe(o))throw std::runtime_error("pipe creation failed");if(pipe(e)){close(o[0]);close(o[1]);throw std::runtime_error("pipe creation failed");}std::vector<char*>av;for(auto&s:args)av.push_back(const_cast<char*>(s.c_str()));av.push_back(nullptr);pid_t child=fork();if(child==0){int in=open("/dev/null",O_RDONLY);if(in>=0){dup2(in,STDIN_FILENO);if(in>2)close(in);}close(o[0]);close(e[0]);dup2(o[1],STDOUT_FILENO);dup2(e[1],STDERR_FILENO);if(o[1]>2)close(o[1]);if(e[1]>2)close(e[1]);execv(av[0],av.data());_exit(127);}close(o[1]);close(e[1]);if(child<0){close(o[0]);close(e[0]);throw std::runtime_error("FFprobe launch failed");}fcntl(o[0],F_SETFL,fcntl(o[0],F_GETFL)|O_NONBLOCK);fcntl(e[0],F_SETFL,fcntl(e[0],F_GETFL)|O_NONBLOCK);Query q;size_t errors=0;bool oe=false,ee=false,done=false,overflow=false;int st=0;auto end=Clock::now()+std::chrono::seconds(sec);
 auto drain=[&](int fd,bool&ended,bool stdout_pipe){char b[8192];auto n=read(fd,b,sizeof b);if(n==0){ended=true;return;}if(n<0)return;if(stdout_pipe){if(q.out.size()+size_t(n)>2*1024*1024)overflow=true;else q.out.append(b,size_t(n));}else{errors+=size_t(n);if(errors>256*1024)overflow=true;}};
 while(!cancel&&Clock::now()<end&&!overflow){if(!oe)drain(o[0],oe,true);if(!ee)drain(e[0],ee,false);if(!done){auto n=waitpid(child,&st,WNOHANG);if(n==child)done=true;else if(n<0){done=true;st=-1;}}if(done&&oe&&ee)break;std::this_thread::sleep_for(std::chrono::milliseconds(10));}close(o[0]);close(e[0]);if(!done){kill(child,SIGKILL);waitpid(child,&st,0);}stop(cancel);if(overflow)throw std::runtime_error("FFprobe output cap");if(!done||!oe||!ee)throw std::runtime_error("FFprobe timeout/incomplete output");q.code=st>=0&&WIFEXITED(st)?WEXITSTATUS(st):-1;q.diagnostics=errors>0;return q;}
#endif
struct Stream{std::map<std::string,std::string>labels,nums;};
struct Report{std::string extension,container,duration,bitrate;U size=0;bool packet=false,diagnostics=false,risk=false;std::vector<Stream> streams;std::vector<std::pair<std::string,std::string>> findings;};
std::string value(const std::string&s){if(s.empty()||s.size()>512)return {};if(s.front()!='"'){if(s.find_first_of("\r\n\t")!=std::string::npos)return {};return s;}if(s.size()<2||s.back()!='"')return {};std::string out;for(size_t i=1;i+1<s.size();++i){unsigned char c=s[i];if(c=='\\'){if(++i+1>=s.size())return {};c=s[i];if(c!='\\'&&c!='"')return {};}if(c<32||c>=127)return {};out+=char(c);if(out.size()>120)return {};}return out;}
std::string label(std::string s){if(s=="N/A"||s=="unknown"||s.size()>120||std::any_of(s.begin(),s.end(),[](unsigned char c){return c<32||c>=127;}))return {};return s;}
std::string integer(const std::string&s,U max){if(s.empty()||s.size()>20||s.find_first_not_of("0123456789")!=std::string::npos)return {};try{auto v=std::stoull(s);if(v<=max)return std::to_string(v);}catch(...){}return {};}
std::string real(const std::string&s,double lo,double hi){try{size_t n=0;double v=std::stod(s,&n);if(n==s.size()&&std::isfinite(v)&&v>=lo&&v<=hi){std::ostringstream o;o<<std::setprecision(12)<<v;return o.str();}}catch(...){}return {};}
std::string rate(const std::string&s){auto pos=s.find('/');if(pos==std::string::npos)return {};auto a=real(s.substr(0,pos),0,1e16),b=real(s.substr(pos+1),0,1e16);if(a.empty()||b.empty()||std::stod(b)<=0)return {};double v=std::stod(a)/std::stod(b);if(v<=0||v>10000||!std::isfinite(v))return {};std::ostringstream o;o<<std::setprecision(12)<<v;return o.str();}
std::string get(const std::map<std::string,std::string>&m,const std::string&k){auto it=m.find(k);return it==m.end()?"":it->second;}
bool one_of(const std::string&s,std::initializer_list<const char*>v){for(auto x:v)if(s==x)return true;return false;}
Report normalize(const std::string&raw,U size,const std::string&ext,bool packets,bool diag){if(raw.size()>2*1024*1024)throw std::runtime_error("FFprobe output cap");Report r;r.size=size;r.extension=ext;r.packet=packets;r.diagnostics=diag;std::map<unsigned,Stream> streams;std::istringstream f(raw);std::string line;size_t lines=0;while(std::getline(f,line)){if(++lines>100000)throw std::runtime_error("metadata line cap");auto eq=line.find('=');if(eq==std::string::npos)continue;auto k=line.substr(0,eq),v=value(line.substr(eq+1));if(v.empty())continue;if(k=="format.format_name")r.container=label(v);else if(k=="format.duration")r.duration=real(v,0,1e16);else if(k=="format.bit_rate")r.bitrate=integer(v,100000000000000ULL);else if(k.rfind("streams.stream.",0)==0){auto pos=k.find('.',15);if(pos==std::string::npos)continue;auto id=integer(k.substr(15,pos-15),127);if(id.empty())throw std::runtime_error("stream metadata cap");auto field=k.substr(pos+1);auto&st=streams[unsigned(std::stoul(id))];static const std::map<std::string,std::string>labels={{"codec_type","type"},{"codec_name","codec"},{"profile","profile"},{"pix_fmt","pixel_format"},{"color_space","color_space"},{"color_transfer","color_transfer"},{"color_primaries","color_primaries"},{"channel_layout","channel_layout"},{"field_order","field_order"}};auto it=labels.find(field);if(it!=labels.end()){auto t=label(v);if(it->second=="type"&&!one_of(t,{"video","audio","subtitle","data","attachment"}))t="unknown";if(!t.empty())st.labels[it->second]=t;continue;}static const std::map<std::string,std::pair<std::string,U>>nums={{"index",{"index",10000}},{"width",{"width",1000000}},{"height",{"height",1000000}},{"channels",{"channels",1024}},{"sample_rate",{"sample_rate",10000000}},{"bit_rate",{"bit_rate",100000000000000ULL}},{"nb_frames",{"frames",10000000000000000ULL}},{"nb_read_packets",{"packets",10000000000000000ULL}}};auto n=nums.find(field);if(n!=nums.end()){auto x=integer(v,n->second.second);if(!x.empty())st.nums[n->second.first]=x;}else if(field=="duration"){auto x=real(v,0,1e16);if(!x.empty())st.nums["duration"]=x;}else if(field=="avg_frame_rate"||field=="r_frame_rate"){auto x=rate(v);if(!x.empty())st.nums[field=="avg_frame_rate"?"average_fps":"reported_fps"]=x;}else if(field=="tags.rotate"||field.rfind("side_data_list.side_data.",0)==0&&field.size()>=9&&field.substr(field.size()-9)==".rotation"){auto x=real(v,-36000,36000);if(!x.empty())st.nums["rotation"]=x;}}}
 for(auto&kv:streams){auto&s=kv.second;if(!s.labels.count("type"))s.labels["type"]="unknown";if(!s.nums.count("index"))s.nums["index"]=std::to_string(kv.first);r.streams.push_back(std::move(s));}auto add=[&](std::string severity,std::string code){r.findings.push_back({std::move(severity),std::move(code)});};if(diag)add("warning","probe-diagnostics");if(r.streams.empty()){add("risk","no-streams");r.risk=true;}bool av=false;for(auto&s:r.streams){auto type=get(s.labels,"type"),codec=get(s.labels,"codec"),pix=get(s.labels,"pixel_format"),id=get(s.nums,"index");auto flag=[&](std::string severity,std::string code){add(severity,code+"-stream-"+id);};if(codec.empty())flag("warning","unknown-codec");if(type=="video"){av=true;if(one_of(codec,{"hevc","av1","vp9","mpeg4","mpeg2video","prores","dnxhd"}))flag("info","video-compat");if(!pix.empty()&&!one_of(pix,{"yuv420p","yuvj420p","nv12"}))flag("info","pixel-format");if(one_of(get(s.labels,"color_transfer"),{"smpte2084","arib-std-b67"}))flag("info","hdr");auto rot=get(s.nums,"rotation");if(!rot.empty()&&std::fmod(std::stod(rot),360)!=0)flag("info","rotation");if(get(s.nums,"width").empty()||get(s.nums,"width")=="0"||get(s.nums,"height").empty()||get(s.nums,"height")=="0")flag("warning","dimensions");}else if(type=="audio"){av=true;if(one_of(codec,{"dts","truehd","eac3","ac3","alac","opus","flac","vorbis"}))flag("info","audio-compat");auto ch=get(s.nums,"channels");if(!ch.empty()&&std::stoull(ch)>2)flag("info","multichannel");}if(packets&&(type=="video"||type=="audio")&&(get(s.nums,"packets").empty()||get(s.nums,"packets")=="0"))flag("warning","packet-count");}if(!av)add("warning","no-av");if(r.duration.empty())add("info","unknown-duration");else if(std::stod(r.duration)==0&&av)add("warning","zero-duration");return r;}
Report inspect(const fs::path&p,const fs::path&explicit_tool,bool packets,int sec,std::atomic<bool>&cancel){if(sec<1||sec>120)throw std::runtime_error("timeout 1..120 seconds");stop(cancel);Media m(p);auto ff=tool(m,explicit_tool);auto q=bounded(command(m,ff,packets),sec,cancel);m.verify();if(q.code!=0)throw std::runtime_error("FFprobe could not parse selected file (damaged, unsupported or mislabeled possible)");return normalize(q.out,m.size,m.extension,packets,q.diagnostics);}
std::string json(const Report&r){std::ostringstream o;o<<"{\"schema\":2,\"extension\":"<<esc(r.extension)<<",\"file_size\":"<<r.size<<",\"container\":"<<(r.container.empty()?"null":esc(r.container))<<",\"duration\":"<<(r.duration.empty()?"null":r.duration)<<",\"bit_rate\":"<<(r.bitrate.empty()?"null":r.bitrate)<<",\"probe_mode\":"<<esc(r.packet?"packet walk":"metadata")<<",\"diagnostics_present\":"<<(r.diagnostics?"true":"false")<<",\"streams\":[";bool comma=false;for(auto&s:r.streams){if(comma)o<<',';comma=true;o<<'{';bool c=false;for(auto&x:s.labels){if(c)o<<',';c=true;o<<esc(x.first)<<':'<<esc(x.second);}for(auto&x:s.nums){if(c)o<<',';c=true;o<<esc(x.first)<<':'<<x.second;}o<<'}';}o<<"],\"findings\":[";comma=false;for(auto&x:r.findings){if(comma)o<<',';comma=true;o<<"{\"severity\":"<<esc(x.first)<<",\"code\":"<<esc(x.second)<<'}';}o<<"],\"warning\":\"Metadata/packet parsing is not a full decode or a guarantee of playability, safety or absence of corruption.\"}";return o.str();}
std::string plain(const Report&r){std::ostringstream o;o<<r.container<<" | "<<(r.packet?"packet walk":"metadata")<<" | "<<r.size<<" bytes | duration "<<(r.duration.empty()?"Unknown":r.duration)<<" s | bitrate "<<(r.bitrate.empty()?"Unknown":r.bitrate)<<" bps\n"<<(r.diagnostics?"FFprobe error-level diagnostics present":"No error-level diagnostics emitted")<<"\n";for(auto&s:r.streams){o<<"Stream "<<get(s.nums,"index")<<" "<<get(s.labels,"type")<<" "<<get(s.labels,"codec")<<'\n';for(auto&x:s.labels)if(x.first!="type"&&x.first!="codec")o<<"  "<<x.first<<": "<<x.second<<'\n';for(auto&x:s.nums)if(x.first!="index")o<<"  "<<x.first<<": "<<x.second<<'\n';}for(auto&x:r.findings)o<<x.first<<" "<<x.second<<'\n';o<<"Metadata/packet parsing is not full decode, synchronization or playability proof.\n";return o.str();}
bool export_new(const fs::path&p,const std::string&s){
#ifdef _WIN32
 HANDLE h=CreateFileW(p.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);if(h==INVALID_HANDLE_VALUE)return false;DWORD n=0;BOOL ok=WriteFile(h,s.data(),DWORD(s.size()),&n,nullptr);CloseHandle(h);return ok&&n==s.size();
#else
 int fd=open(p.c_str(),O_WRONLY|O_CREAT|O_EXCL,0600);if(fd<0)return false;size_t n=0;while(n<s.size()){auto w=write(fd,s.data()+n,s.size()-n);if(w<=0){close(fd);return false;}n+=size_t(w);}return close(fd)==0;
#endif
}
#ifdef _WIN32
HWND gfile,gtool,gpick,gpicktool,gtimeout,gpacket,gscan,gstop,gsave,gout;std::atomic<bool>gcancel{false};std::thread gworker;Report greport;bool gactive=false,ghave=false;std::string gerror;
std::wstring getText(HWND h){int n=GetWindowTextLengthW(h);std::wstring s(n+1,L'\0');GetWindowTextW(h,s.data(),n+1);s.resize(n);return s;}
void show(std::string s){std::string t;for(char c:s){if(c=='\n')t+='\r';t+=c;}auto w=wide(t);SetWindowTextW(gout,w.c_str());}
void enabled(bool on){gactive=on;for(HWND h:{gfile,gtool,gpick,gpicktool,gtimeout,gpacket,gscan})EnableWindow(h,!on);EnableWindow(gstop,on);EnableWindow(gsave,!on&&ghave);}
void pick(HWND w,bool toolpath){wchar_t path[32768]{};OPENFILENAMEW f{};f.lStructSize=sizeof f;f.hwndOwner=w;f.lpstrFilter=toolpath?L"FFprobe executable\0ffprobe.exe\0\0":L"Media files\0*.mp4;*.mov;*.m4a;*.mkv;*.webm;*.avi;*.wav;*.flac;*.mp3;*.ogg;*.opus;*.aac;*.aiff;*.wmv;*.flv;*.ts\0All files\0*.*\0\0";f.lpstrFile=path;f.nMaxFile=32768;f.Flags=OFN_FILEMUSTEXIST|OFN_NOCHANGEDIR;if(GetOpenFileNameW(&f)){if(toolpath&&MessageBoxW(w,L"Only choose FFprobe from a trusted installed FFmpeg distribution. This program will execute that parser, not the media. Continue?",L"MediaDoctor",MB_YESNO|MB_ICONWARNING)!=IDYES)return;SetWindowTextW(toolpath?gtool:gfile,path);}}
void start(HWND w){if(gactive)return;try{fs::path p=getText(gfile),t=getText(gtool);if(p.empty())throw std::runtime_error("select media file");auto secs=integer(utf8(getText(gtimeout).c_str()),120);if(secs.empty()||secs=="0")throw std::runtime_error("timeout 1..120");bool packet=SendMessageW(gpacket,BM_GETCHECK,0,0)==BST_CHECKED;gcancel=false;ghave=false;enabled(true);show("Running trusted FFprobe parser only. No playback, conversion or extraction...");gworker=std::thread([w,p,t,packet,secs]{try{greport=inspect(p,t,packet,std::stoi(secs),gcancel);PostMessageW(w,WM_APP+1,0,0);}catch(const Cancelled&){PostMessageW(w,WM_APP+1,2,0);}catch(const std::exception&e){gerror=e.what();PostMessageW(w,WM_APP+1,1,0);}});}catch(const std::exception&e){MessageBoxW(w,wide(e.what()).c_str(),L"MediaDoctor",MB_OK|MB_ICONERROR);}}
void save(HWND w){wchar_t path[32768]{};OPENFILENAMEW f{};f.lStructSize=sizeof f;f.hwndOwner=w;f.lpstrFilter=L"Technical JSON\0*.json\0\0";f.lpstrFile=path;f.nMaxFile=32768;f.lpstrDefExt=L"json";f.Flags=OFN_OVERWRITEPROMPT|OFN_NOCHANGEDIR;if(GetSaveFileNameW(&f)&&!export_new(path,json(greport)))MessageBoxW(w,L"Cannot create new file; no overwrite.",L"MediaDoctor",MB_OK|MB_ICONERROR);}
LRESULT CALLBACK wnd(HWND w,UINT m,WPARAM wp,LPARAM lp){switch(m){case WM_CREATE:{auto mk=[&](const wchar_t*c,const wchar_t*t,DWORD st,int x,int y,int width,int h,int id=0){auto hnd=CreateWindowExW(0,c,t,WS_CHILD|WS_VISIBLE|st,x,y,width,h,w,(HMENU)(INT_PTR)id,GetModuleHandleW(nullptr),nullptr);SendMessageW(hnd,WM_SETFONT,(WPARAM)GetStockObject(DEFAULT_GUI_FONT),TRUE);return hnd;};mk(L"STATIC",L"MEDIADOCTOR 0.2 | Read-only media metadata, no playback",0,16,12,800,25);mk(L"STATIC",L"Media file",0,16,45,120,24);gfile=mk(L"EDIT",L"",WS_BORDER,140,43,500,26,10);gpick=mk(L"BUTTON",L"Browse",0,650,43,110,26,11);mk(L"STATIC",L"Trusted FFprobe",0,16,79,120,24);gtool=mk(L"EDIT",L"",WS_BORDER,140,77,500,26,12);gpicktool=mk(L"BUTTON",L"Select tool",0,650,77,110,26,13);mk(L"STATIC",L"Timeout seconds",0,16,116,125,24);gtimeout=mk(L"EDIT",L"30",WS_BORDER,140,114,65,26,14);gpacket=mk(L"BUTTON",L"Optional packet walk",BS_AUTOCHECKBOX,220,114,180,26,15);gscan=mk(L"BUTTON",L"Inspect",0,410,114,100,28,16);gstop=mk(L"BUTTON",L"Cancel",0,520,114,85,28,17);gsave=mk(L"BUTTON",L"Save JSON",0,615,114,110,28,18);gout=mk(L"EDIT",L"Choose media and trusted installed FFprobe. No automatic download, media playback or conversion.",WS_BORDER|ES_MULTILINE|ES_READONLY|WS_VSCROLL|WS_HSCROLL,16,154,790,390,19);enabled(false);return 0;}
 case WM_SIZE:if(gout)MoveWindow(gout,16,154,std::max(100,int(LOWORD(lp))-32),std::max(100,int(HIWORD(lp))-170),TRUE);return 0;case WM_COMMAND:switch(LOWORD(wp)){case 11:pick(w,false);break;case 13:pick(w,true);break;case 16:start(w);break;case 17:gcancel=true;break;case 18:if(ghave&&!gactive)save(w);break;}return 0;
 case WM_APP+1:if(gworker.joinable())gworker.join();ghave=!wp;enabled(false);show(wp==2?"Cancelled.":wp?gerror:plain(greport));return 0;case WM_CLOSE:gcancel=true;if(gworker.joinable())gworker.join();DestroyWindow(w);return 0;case WM_DESTROY:PostQuitMessage(0);return 0;}return DefWindowProcW(w,m,wp,lp);}
int gui(){WNDCLASSW c{};c.lpfnWndProc=wnd;c.hInstance=GetModuleHandleW(nullptr);c.lpszClassName=L"MediaDoctorNative";c.hCursor=LoadCursorW(nullptr,IDC_ARROW);c.hbrBackground=(HBRUSH)(COLOR_WINDOW+1);if(!RegisterClassW(&c))return 1;HWND w=CreateWindowW(c.lpszClassName,L"MediaDoctor 0.2",WS_OVERLAPPEDWINDOW,CW_USEDEFAULT,CW_USEDEFAULT,880,620,nullptr,nullptr,c.hInstance,nullptr);if(!w)return 1;ShowWindow(w,SW_SHOW);MSG msg;while(GetMessageW(&msg,nullptr,0,0)>0){TranslateMessage(&msg);DispatchMessageW(&msg);}return 0;}
#else
int gui(){std::cerr<<"Native GUI currently Windows only; use CLI.\n";return 1;}
#endif
std::atomic<bool>cli_stop{false};
#ifdef _WIN32
BOOL WINAPI stop_signal(DWORD type){if(type==CTRL_C_EVENT||type==CTRL_BREAK_EVENT){cli_stop=true;return TRUE;}return FALSE;}
#else
void stop_signal(int){cli_stop=true;}
#endif
void check(bool v,const char*m){if(!v)throw std::runtime_error(m);}
void selftest(){check(rate("30000/1001")!=""&&rate("0/0").empty(),"FPS rational");check(integer("9223372036854775808",100).empty(),"int bound");check(real("NaN",0,100).empty(),"finite");auto d=normalize("format.format_name=\"matroska,webm\"\nformat.duration=\"5.0\"\nformat.filename=\"secret/path\"\nstreams.stream.0.index=0\nstreams.stream.0.codec_type=\"video\"\nstreams.stream.0.codec_name=\"hevc\"\nstreams.stream.0.width=1920\nstreams.stream.0.height=1080\nstreams.stream.0.color_transfer=\"smpte2084\"\nstreams.stream.0.avg_frame_rate=\"30000/1001\"\nstreams.stream.0.side_data_list.side_data.0.rotation=90\nstreams.stream.0.tags.title=\"PRIVATE-TITLE\"\nstreams.stream.1.codec_type=\"audio\"\nstreams.stream.1.channels=6\nstreams.stream.1.codec_name=\"opus\"\n",1000,".mkv",true,true);check(d.streams.size()==2&&get(d.streams[0].nums,"width")=="1920","stream parse");auto j=json(d);check(j.find("secret/path")==std::string::npos&&j.find("PRIVATE-TITLE")==std::string::npos,"privacy");check(j.find("hdr-stream-0")!=std::string::npos&&j.find("rotation-stream-0")!=std::string::npos,"HDR/rotation");check(j.find("multichannel-stream-1")!=std::string::npos,"channels");check(j.find("probe-diagnostics")!=std::string::npos&&j.find("packet-count")!=std::string::npos,"diagnostics");check(normalize("",0,".wav",false,false).risk,"no streams");check(demuxers.at(".mp4")=="mov"&&!demuxers.count(".m3u8"),"demuxer allowlist");std::atomic<bool>c{true};bool cancelled=false;try{bounded({"not-a-real-executable"},1,c);}catch(const Cancelled&){cancelled=true;}check(cancelled,"cancel before launch");bool bad=false;try{normalize(std::string(2*1024*1024+1,'x'),1,".wav",false,false);}catch(...){bad=true;}check(bad,"output cap");std::cout<<"Self-test passed (12 assertions; no media launch/playback)\n";}
int run(std::vector<std::string>a){try{if(a.empty()){
#ifdef _WIN32
 return gui();
#else
 a.push_back("--help");
#endif
 }if(a[0]=="--help"){std::cout<<"mediadoctor FILE [--ffprobe ABSOLUTE_TRUSTED_PATH --packet-check --timeout 1..120 --json --output FILE] | gui | --self-test\n";return 0;}if(a[0]=="gui"||a[0]=="--gui")return gui();if(a[0]=="--self-test"){selftest();return 0;}bool j=false,packet=false;int sec=30;std::string path,ff;for(size_t i=1;i<a.size();++i){if(a[i]=="--json")j=true;else if(a[i]=="--packet-check")packet=true;else if(i+1<a.size()&&a[i]=="--timeout"){auto x=integer(a[++i],120);if(x.empty()||x=="0")throw std::runtime_error("timeout 1..120");sec=std::stoi(x);}else if(i+1<a.size()&&a[i]=="--ffprobe")ff=a[++i];else if(i+1<a.size()&&a[i]=="--output")path=a[++i];else throw std::runtime_error("invalid option");}
#ifdef _WIN32
 SetConsoleCtrlHandler(stop_signal,TRUE);
#else
 signal(SIGINT,stop_signal);
#endif
 auto r=inspect(fs::u8path(a[0]),fs::u8path(ff),packet,sec,cli_stop);if(path.empty())std::cout<<(j?json(r):plain(r))<<'\n';else if(!export_new(fs::u8path(path),json(r)))throw std::runtime_error("cannot create new output");return r.risk||r.diagnostics?2:0;}catch(const Cancelled&){std::cerr<<"Cancelled.\n";return 130;}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
int entry(int argc,char**argv){std::vector<std::string>a;
#ifdef _WIN32
 int n=0;auto v=CommandLineToArgvW(GetCommandLineW(),&n);if(!v)return 1;for(int i=1;i<n;++i)a.push_back(utf8(v[i]));LocalFree(v);
#else
 for(int i=1;i<argc;++i)a.emplace_back(argv[i]);
#endif
 return run(a);}
#if defined(_WIN32) && defined(DESKTOP_ENTRY)
int WINAPI WinMain(HINSTANCE,HINSTANCE,LPSTR,int){return entry(0,nullptr);}
#else
int main(int argc,char**argv){return entry(argc,argv);}
#endif
