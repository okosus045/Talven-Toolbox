#include <algorithm>
#include <cstdint>
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <limits>
#include <optional>
#include <sstream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>
#ifdef _WIN32
#include <windows.h>
#include <dwmapi.h>
#include <commdlg.h>
#else
#include <unistd.h>
#include <fcntl.h>
#endif
using namespace std;
namespace fs=std::filesystem;
using I=int64_t;using U=uint64_t;
struct Rect{I l,t,r,b;I width()const{return r-l;}I height()const{return b-t;}U area()const{return U(width())*U(height());}};
bool operator==(const Rect&a,const Rect&b){return a.l==b.l&&a.t==b.t&&a.r==b.r&&a.b==b.b;}
void valid(Rect a){for(I x:{a.l,a.t,a.r,a.b})if(x<numeric_limits<int32_t>::min()||x>numeric_limits<int32_t>::max())throw runtime_error("Coordinate outside signed 32-bit range");if(a.r<=a.l||a.b<=a.t)throw runtime_error("Invalid rectangle: left<right and top<bottom required");}
struct Monitor{Rect display,work;};
struct Window{unsigned long pid;Rect rect;};
struct Result{Window window;double display_fraction,work_fraction;string status;optional<size_t>monitor;optional<Rect>proposed;};
struct Report{string source;vector<Monitor>monitors;vector<Result>windows;vector<string>warnings;};
void valid(Monitor m){valid(m.display);valid(m.work);if(m.work.l<m.display.l||m.work.t<m.display.t||m.work.r>m.display.r||m.work.b>m.display.b)throw runtime_error("Workarea must be contained in display");}
optional<Rect> clip(Rect a,Rect b){Rect x{max(a.l,b.l),max(a.t,b.t),min(a.r,b.r),min(a.b,b.b)};if(x.r<=x.l||x.b<=x.t)return {};return x;}
U overlap(Rect a,Rect b){auto x=clip(a,b);return x?x->area():0;}
U covered(Rect target,const vector<Rect>&regions){vector<Rect>parts;vector<I>xs;for(auto&r:regions)if(auto p=clip(target,r)){parts.push_back(*p);xs.push_back(p->l);xs.push_back(p->r);}sort(xs.begin(),xs.end());xs.erase(unique(xs.begin(),xs.end()),xs.end());U total=0;
 for(size_t i=1;i<xs.size();i++){I l=xs[i-1],r=xs[i];vector<pair<I,I>>ys;for(auto&p:parts)if(p.l<=l&&p.r>=r)ys.emplace_back(p.t,p.b);if(ys.empty())continue;sort(ys.begin(),ys.end());I low=ys[0].first,high=ys[0].second,span=0;for(auto&y:ys){if(y.first<=high)high=max(high,y.second);else{span+=high-low;low=y.first;high=y.second;}}span+=high-low;total+=U(r-l)*U(span);}
 return total;
}
long double distance(Rect a,Rect b){long double dx=max({b.l-a.r,a.l-b.r,I(0)}),dy=max({b.t-a.b,a.t-b.b,I(0)});return dx*dx+dy*dy;}
Result analyze(Window w,const vector<Monitor>&monitors){valid(w.rect);if(monitors.empty()||monitors.size()>64)throw runtime_error("Need 1–64 monitors");vector<Rect>ds,ws;for(auto&m:monitors){valid(m);ds.push_back(m.display);ws.push_back(m.work);}Rect r=w.rect;U da=covered(r,ds),wa=covered(r,ws),area=r.area();string status=da==0?"off_screen":da<area?"partly_off_screen":wa<area?"outside_workarea":"visible_in_workarea";Result x{w,double(da)/double(area),double(wa)/double(area),status,{},{}};
 if(status!="visible_in_workarea"){size_t i=0;for(size_t j=1;j<monitors.size();j++)if(overlap(r,ws[j])>overlap(r,ws[i])||(overlap(r,ws[j])==overlap(r,ws[i])&&distance(r,ws[j])<distance(r,ws[i])))i=j;Rect a=ws[i];I width=min(r.width(),a.width()),height=min(r.height(),a.height());I l=clamp(r.l,a.l,a.r-width),t=clamp(r.t,a.t,a.b-height);x.monitor=i+1;x.proposed=Rect{l,t,l+width,t+height};}
 return x;
}
Report review(vector<Window>w,vector<Monitor>m,string source="manual",vector<string>warnings={}){if(w.size()>1024||m.empty()||m.size()>64)throw runtime_error("Window/monitor inventory outside limits");for(auto&x:m)valid(x);Report r{source,std::move(m),{},std::move(warnings)};for(auto&x:w)r.windows.push_back(analyze(x,r.monitors));return r;}
Report demo(){return review({{0,{-380,80,-80,580}},{0,{680,100,1070,510}},{0,{90,80,480,460}}},{{{0,0,800,600},{0,0,800,550}}},"synthetic_demo");}
string quote(const string&s){ostringstream out;out<<"\"";for(unsigned char c:s){if(c=='"'||c=='\\')out<<'\\'<<char(c);else if(c<32)out<<"\\u"<<hex<<setw(4)<<setfill('0')<<int(c)<<dec;else out<<char(c);}out<<"\"";return out.str();}
string json_rect(Rect r){return "{\"left\":"+to_string(r.l)+",\"top\":"+to_string(r.t)+",\"right\":"+to_string(r.r)+",\"bottom\":"+to_string(r.b)+"}";}
string json_report(const Report&r){ostringstream s;s<<setprecision(10)<<"{\"schema\":1,\"source\":"<<quote(r.source)<<",\"monitors\":[";bool first=true;for(auto&m:r.monitors){if(!first)s<<",";first=false;s<<"{\"display\":"<<json_rect(m.display)<<",\"work\":"<<json_rect(m.work)<<"}";}s<<"],\"windows\":[";first=true;for(auto&w:r.windows){if(!first)s<<",";first=false;s<<"{\"pid\":"<<w.window.pid<<",\"rect\":"<<json_rect(w.window.rect)<<",\"display_fraction\":"<<w.display_fraction<<",\"work_fraction\":"<<w.work_fraction<<",\"status\":"<<quote(w.status)<<",\"suggested_monitor\":"<<(w.monitor?to_string(*w.monitor):"null")<<",\"proposed_rect\":"<<(w.proposed?json_rect(*w.proposed):"null")<<"}";}s<<"],\"warnings\":[";first=true;for(auto&v:r.warnings){if(!first)s<<",";first=false;s<<quote(v);}s<<"],\"caveat\":\"Rectangles only, not occlusion, user intent, hardware or visibility guarantee. Preview does not modify windows.\"}\n";return s.str();}
#ifdef _WIN32
Rect from_win(RECT r){return {r.left,r.top,r.right,r.bottom};}
struct Collection{vector<Monitor>m;vector<Window>w;bool mon_failed=false,limited=false;size_t skipped=0;};
BOOL CALLBACK mon_cb(HMONITOR h,HDC,LPRECT,LPARAM data){auto&c=*reinterpret_cast<Collection*>(data);if(c.m.size()>=64){c.mon_failed=true;return FALSE;}MONITORINFO info{};info.cbSize=sizeof(info);if(!GetMonitorInfoW(h,&info)){c.mon_failed=true;return FALSE;}try{Monitor m{from_win(info.rcMonitor),from_win(info.rcWork)};valid(m);c.m.push_back(m);}catch(...){c.mon_failed=true;return FALSE;}return TRUE;}
BOOL CALLBACK win_cb(HWND h,LPARAM data){auto&c=*reinterpret_cast<Collection*>(data);if(!IsWindowVisible(h)||IsIconic(h))return TRUE;DWORD cloak=0;if(SUCCEEDED(DwmGetWindowAttribute(h,DWMWA_CLOAKED,&cloak,sizeof cloak))&&cloak)return TRUE;if(c.w.size()>=1024){c.limited=true;return FALSE;}DWORD pid=0;RECT r{};if(!GetWindowThreadProcessId(h,&pid)||!pid||!GetWindowRect(h,&r)){c.skipped++;return TRUE;}try{auto rect=from_win(r);valid(rect);c.w.push_back({pid,rect});}catch(...){c.skipped++;}return TRUE;}
Report collect(){Collection c;if(!EnumDisplayMonitors(nullptr,nullptr,mon_cb,reinterpret_cast<LPARAM>(&c))||c.mon_failed||c.m.empty())throw runtime_error("Complete monitor geometry unavailable");if(!EnumWindows(win_cb,reinterpret_cast<LPARAM>(&c))&&!c.limited)throw runtime_error("Window inventory unavailable");vector<string>w={"GetWindowRect can include invisible borders and DPI virtualization; geometry may be approximate. Minimized and known cloaked windows omitted; cloaking may be unknown."};if(c.skipped)w.push_back(to_string(c.skipped)+" windows omitted: invalid or unreadable geometry");if(c.limited)w.push_back("Window inventory truncated at 1024");return review(std::move(c.w),std::move(c.m),"windows_geometry",std::move(w));}
wstring wide(const string&s){int n=MultiByteToWideChar(CP_UTF8,0,s.data(),int(s.size()),nullptr,0);if(n<=0)return {};wstring out(n,L'\0');MultiByteToWideChar(CP_UTF8,0,s.data(),int(s.size()),out.data(),n);return out;}
#else
Report collect(){throw runtime_error("Live collection supported on Windows; use demo/manual");}
#endif
void write_new(const fs::path&p,const string&s){
#ifdef _WIN32
 HANDLE h=CreateFileW(p.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);if(h==INVALID_HANDLE_VALUE)throw runtime_error("Cannot create new output");DWORD n=0;BOOL ok=WriteFile(h,s.data(),DWORD(s.size()),&n,nullptr);CloseHandle(h);if(!ok||n!=s.size())throw runtime_error("Incomplete report; partial new file may remain");
#else
 int fd=open(p.c_str(),O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0600);if(fd<0)throw runtime_error("Cannot create new output");size_t n=0;while(n<s.size()){ssize_t z=write(fd,s.data()+n,s.size()-n);if(z<=0){close(fd);throw runtime_error("Incomplete report; partial new file may remain");}n+=size_t(z);}close(fd);
#endif
}
void require(bool b){if(!b)throw runtime_error("Synthetic check failed");}
void test(){Monitor m{{0,0,800,600},{0,0,800,550}};auto r=analyze({1,{10,20,20,30}},{m});require(r.status=="visible_in_workarea"&&!r.proposed);
 r=analyze({1,{-200,20,-100,130}},{m});require(r.status=="off_screen"&&r.proposed==Rect{0,20,100,130});
 r=analyze({1,{-10,0,10,10}},{m});require(r.display_fraction==.5);
 r=analyze({1,{0,530,50,580}},{m});require(r.status=="outside_workarea"&&r.work_fraction==.4);
 r=analyze({1,{-100,-100,1000,800}},{m});require(r.proposed==m.work);
 Monitor n{{-800,0,0,600},{-800,0,0,550}};r=analyze({1,{-850,0,-650,100}},{n,m});require(r.proposed->l==-800);
 r=analyze({1,{-100,0,100,100}},{n,m});require(!r.proposed);
 require(covered({0,0,100,100},{{0,0,60,100},{40,0,100,100}})==10000);
 n={{900,0,1700,600},{900,0,1700,550}};r=analyze({2,{750,0,950,100}},{m,n});require(r.display_fraction==.5);
 r=analyze({2,{2080,0,2200,100}},{m,n});require(r.monitor==2);
 bool bad=false;try{valid(Rect{0,0,0,1});}catch(...){bad=true;}require(bad);
 bad=false;try{valid(Monitor{{0,0,100,100},{-10,0,100,100}});}catch(...){bad=true;}require(bad);
 bad=false;try{analyze({1,{0,0,1,1}},{});}catch(...){bad=true;}require(bad);
 bad=false;try{review(vector<Window>(1025,Window{1,{0,0,1,1}}),{m});}catch(...){bad=true;}require(bad);
 require(demo().windows.size()==3&&demo().source=="synthetic_demo");require(json_report(demo()).find("title")==string::npos);
 Rect ext{numeric_limits<int32_t>::min(),numeric_limits<int32_t>::min(),numeric_limits<int32_t>::max(),numeric_limits<int32_t>::max()};require(covered(ext,{ext})==ext.area());
 cout<<"17 synthetic geometry/privacy checks passed\n";
}
#ifdef _WIN32
namespace gui{
 HWND mainw,list,canvas,scan,synthetic,savebtn,status;optional<Report> current;
 string rect_text(Rect r){return to_string(r.l)+","+to_string(r.t)+" -> "+to_string(r.r)+","+to_string(r.b);}
 void show(Report r){current=std::move(r);SendMessageW(list,LB_RESETCONTENT,0,0);for(auto&w:current->windows){ostringstream s;s<<(w.window.pid?to_string(w.window.pid):"demo")<<"   |   "<<w.status<<"  |  display "<<fixed<<setprecision(1)<<w.display_fraction*100<<"% / work "<<w.work_fraction*100<<"%  |  "<<rect_text(w.window.rect);if(w.proposed)s<<"  |  fit "<<rect_text(*w.proposed);auto line=wide(s.str());SendMessageW(list,LB_ADDSTRING,0,(LPARAM)line.c_str());}if(!current->windows.empty())SendMessageW(list,LB_SETCURSEL,0,0);
 string msg=current->source+" / "+to_string(current->windows.size())+" windows. ";for(auto&w:current->warnings)msg+=w+" ";SetWindowTextW(status,wide(msg).c_str());EnableWindow(savebtn,TRUE);InvalidateRect(canvas,nullptr,TRUE);}
 HWND control(const wchar_t*cls,const wchar_t*label,DWORD style,int id){HWND h=CreateWindowExW(0,cls,label,WS_CHILD|WS_VISIBLE|style,0,0,0,0,mainw,(HMENU)(INT_PTR)id,GetModuleHandleW(nullptr),nullptr);SendMessageW(h,WM_SETFONT,(WPARAM)GetStockObject(DEFAULT_GUI_FONT),TRUE);return h;}
 void draw(DRAWITEMSTRUCT*d){HDC dc=d->hDC;RECT box=d->rcItem;HBRUSH bg=CreateSolidBrush(RGB(26,38,52));FillRect(dc,&box,bg);DeleteObject(bg);if(!current)return;
 LRESULT index=SendMessageW(list,LB_GETCURSEL,0,0);const Result*w=nullptr;if(index>=0&&size_t(index)<current->windows.size())w=&current->windows[size_t(index)];
 auto m=current->monitors.front().display;Rect all=m;auto add=[&](Rect r){all.l=min(all.l,r.l);all.t=min(all.t,r.t);all.r=max(all.r,r.r);all.b=max(all.b,r.b);};for(auto&a:current->monitors)add(a.display);if(w)add(w->window.rect);
 double width=max(20L,box.right-box.left-30),height=max(20L,box.bottom-box.top-30),scale=min(width/all.width(),height/all.height());double ox=box.left+(box.right-box.left-scale*all.width())/2,oy=box.top+(box.bottom-box.top-scale*all.height())/2;
 auto xy=[&](Rect r){return RECT{LONG(ox+(r.l-all.l)*scale),LONG(oy+(r.t-all.t)*scale),LONG(ox+(r.r-all.l)*scale),LONG(oy+(r.b-all.t)*scale)};};
 auto outline=[&](Rect r,COLORREF color,int thickness,int style){auto x=xy(r);HPEN pen=CreatePen(style,thickness,color);auto oldpen=SelectObject(dc,pen),oldbrush=SelectObject(dc,GetStockObject(NULL_BRUSH));Rectangle(dc,x.left,x.top,x.right,x.bottom);SelectObject(dc,oldbrush);SelectObject(dc,oldpen);DeleteObject(pen);};
 SetBkMode(dc,TRANSPARENT);SetTextColor(dc,RGB(235,240,245));int n=0;for(auto&a:current->monitors){auto b=xy(a.display);HBRUSH fill=CreateSolidBrush(RGB(49,67,83));FillRect(dc,&b,fill);DeleteObject(fill);outline(a.display,RGB(162,175,191),1,PS_SOLID);outline(a.work,RGB(100,216,198),2,PS_SOLID);auto text=L"Display "+to_wstring(++n);TextOutW(dc,b.left+4,b.top+4,text.c_str(),int(text.size()));}
 if(w){outline(w->window.rect,RGB(244,189,120),3,PS_SOLID);if(w->proposed)outline(*w->proposed,RGB(255,255,255),1,PS_DASH);}
 }
 LRESULT CALLBACK proc(HWND h,UINT msg,WPARAM wp,LPARAM lp){switch(msg){case WM_CREATE:mainw=h;scan=control(L"BUTTON",L"Scan Windows",BS_PUSHBUTTON,1);synthetic=control(L"BUTTON",L"Synthetic demo",BS_PUSHBUTTON,2);savebtn=control(L"BUTTON",L"Export geometry",BS_PUSHBUTTON,3);status=control(L"STATIC",L"Geometry only; no window moves or reads of content.",SS_LEFT,4);canvas=control(L"STATIC",L"",SS_OWNERDRAW,5);list=control(L"LISTBOX",L"",WS_BORDER|WS_VSCROLL|WS_HSCROLL|LBS_NOTIFY|LBS_NOINTEGRALHEIGHT,6);SendMessageW(list,LB_SETHORIZONTALEXTENT,1400,0);EnableWindow(savebtn,FALSE);return 0;
 case WM_SIZE:{int w=LOWORD(lp),height=HIWORD(lp),split=max(130,height/2);MoveWindow(scan,12,12,130,30,TRUE);MoveWindow(synthetic,150,12,135,30,TRUE);MoveWindow(savebtn,293,12,140,30,TRUE);MoveWindow(status,12,48,max(60,w-24),48,TRUE);MoveWindow(canvas,12,100,max(60,w-24),max(40,split-105),TRUE);MoveWindow(list,12,split,max(60,w-24),max(40,height-split-12),TRUE);return 0;}
 case WM_DRAWITEM:if(wp==5){draw(reinterpret_cast<DRAWITEMSTRUCT*>(lp));return TRUE;}break;
 case WM_COMMAND:if(LOWORD(wp)==1){try{show(collect());}catch(const exception&e){current.reset();SendMessageW(list,LB_RESETCONTENT,0,0);EnableWindow(savebtn,FALSE);InvalidateRect(canvas,nullptr,TRUE);SetWindowTextW(status,wide(e.what()).c_str());}}
 else if(LOWORD(wp)==2)show(demo());else if(LOWORD(wp)==6&&HIWORD(wp)==LBN_SELCHANGE)InvalidateRect(canvas,nullptr,TRUE);
 else if(LOWORD(wp)==3&&current){wchar_t filename[32768]{};OPENFILENAMEW ofn{};ofn.lStructSize=sizeof(ofn);ofn.hwndOwner=h;ofn.lpstrFilter=L"JSON Files\0*.json\0\0";ofn.lpstrFile=filename;ofn.nMaxFile=32768;ofn.lpstrDefExt=L"json";ofn.Flags=OFN_PATHMUSTEXIST|OFN_NOCHANGEDIR;if(GetSaveFileNameW(&ofn))try{write_new(fs::path(filename),json_report(*current));SetWindowTextW(status,L"New geometry report exported");}catch(const exception&e){MessageBoxW(h,wide(e.what()).c_str(),L"Export",MB_OK|MB_ICONERROR);}}return 0;
 case WM_DESTROY:PostQuitMessage(0);return 0;}return DefWindowProcW(h,msg,wp,lp);}
 int launch(){WNDCLASSW c{};c.lpfnWndProc=proc;c.hInstance=GetModuleHandleW(nullptr);c.lpszClassName=L"WindowRescueNative";c.hCursor=LoadCursor(nullptr,IDC_ARROW);c.hbrBackground=(HBRUSH)(COLOR_WINDOW+1);RegisterClassW(&c);HWND h=CreateWindowW(c.lpszClassName,L"WindowRescue — display grey / workarea teal / window amber / fit dashed",WS_OVERLAPPEDWINDOW|WS_VISIBLE,CW_USEDEFAULT,CW_USEDEFAULT,1060,730,nullptr,nullptr,c.hInstance,nullptr);if(!h)return 1;MSG m;while(GetMessageW(&m,nullptr,0,0)>0){TranslateMessage(&m);DispatchMessageW(&m);}return 0;}
}
#endif
int main(int argc,char**argv){try{string action=argc>1?argv[1]:"--gui";if(action=="--self-test"){test();return 0;}if(action=="--version"){cout<<"WindowRescue native 0.2.0\n";return 0;}if(action=="--help"){cout<<"WindowRescue scan|demo [--export new.json]\nWindowRescue manual --display L T R B --workarea L T R B --window L T R B ... [--export new.json]\nWindowRescue --gui | --self-test\n";return 0;}if(action=="--gui"){
#ifdef _WIN32
 return gui::launch();
#else
 throw runtime_error("Native GUI is Windows-only; use demo/manual");
#endif
 }
 if(action!="scan"&&action!="demo"&&action!="manual")throw runtime_error("Unknown command");
 vector<Rect>d,w;vector<Window>windows;optional<fs::path>out;
 for(int i=2;i<argc;i++){string a=argv[i];auto val=[&](){if(i+1==argc)throw runtime_error("Option value missing");return string(argv[++i]);};auto coord=[&](){string v=val();size_t n;I x=stoll(v,&n);if(n!=v.size())throw runtime_error("Invalid coordinate");return x;};
 if(a=="--export")out=fs::u8path(val());else if(action=="manual"&&(a=="--display"||a=="--workarea"||a=="--window")){Rect r{coord(),coord(),coord(),coord()};valid(r);if(a=="--display")d.push_back(r);else if(a=="--workarea")w.push_back(r);else windows.push_back({0,r});if(d.size()>64||w.size()>64||windows.size()>1024)throw runtime_error("Geometry input limit exceeded");}else throw runtime_error("Unknown option: "+a);}
 Report report;if(action=="scan")report=collect();else if(action=="demo")report=demo();else{if(d.size()!=w.size()||windows.empty())throw runtime_error("Provide matching display/workarea and at least one window");vector<Monitor>m;for(size_t i=0;i<d.size();i++)m.push_back({d[i],w[i]});report=review(windows,m);}
 auto json=json_report(report);if(out)write_new(*out,json);cout<<json;return 0;
 }catch(const exception&e){cerr<<"WindowRescue: "<<e.what()<<"\n";return 2;}}
