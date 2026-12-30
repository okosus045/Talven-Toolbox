#pragma once
#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <iomanip>
#include <iostream>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
#include <numeric>
#include <locale>
#ifdef _WIN32
#include <windows.h>
#endif
using namespace std;
static vector<string> tokens(const string& s){istringstream i(s); vector<string> v; string t; while(i>>t){if(v.size()==4096)throw runtime_error("Too many inputs");v.push_back(t);}return v;}
static uint64_t number(const string&s,uint64_t max){if(s.empty())throw runtime_error("Expected unsigned integer");uint64_t x=0;for(char c:s){if(c<'0'||c>'9'||uint64_t(c-'0')>max||x>(max-(c-'0'))/10)throw runtime_error("Invalid integer or outside limit");x=x*10+(c-'0');}return x;}
static unsigned checks=0;
#undef assert
#define assert(expr) do { ++checks; if(!(expr)) throw runtime_error("Self-test failed: " #expr); } while(false)
static string run(const string&);
static void tests();
static const char* title();
static const char* sample();
static const char* help();
static int entry(int argc,char** argv){try{if(argc==2&&string(argv[1])=="--self-test"){tests();cout<<checks<<" self-test checks passed\n";return 0;}if(argc<2||string(argv[1])=="--help"){cout<<title()<<" 0.1.0\n"<<help()<<"\nExample: "<<sample()<<"\n";return 0;}string s;for(int i=1;i<argc;i++){if(i>1)s+=' ';s+=argv[i];}if(s.size()>65536)throw runtime_error("Input too long");cout<<run(s)<<"\n";return 0;}catch(exception&e){cerr<<"Error: "<<e.what()<<"\n";return 2;}}
#ifdef _WIN32
static HWND input,output,notes,button;
static HFONT font;
static HBRUSH bg,field;
static wstring widen(const string&s){return wstring(s.begin(),s.end());}
static LRESULT CALLBACK wnd(HWND h,UINT m,WPARAM w,LPARAM l){
switch(m){
case WM_CREATE:{
bg=CreateSolidBrush(RGB(18,24,33));field=CreateSolidBrush(RGB(30,40,52));
font=CreateFontW(-17,0,0,0,FW_NORMAL,0,0,0,DEFAULT_CHARSET,OUT_DEFAULT_PRECIS,CLIP_DEFAULT_PRECIS,CLEARTYPE_QUALITY,DEFAULT_PITCH,L"Segoe UI");
auto add=[&](DWORD ex,LPCWSTR c,LPCWSTR t,DWORD st,int id){HWND a=CreateWindowExW(ex,c,t,WS_CHILD|WS_VISIBLE|st,0,0,0,0,h,(HMENU)(INT_PTR)id,GetModuleHandleW(nullptr),nullptr);SendMessageW(a,WM_SETFONT,(WPARAM)font,TRUE);return a;};
notes=add(0,L"STATIC",widen(help()).c_str(),SS_LEFT,1);
input=add(WS_EX_CLIENTEDGE,L"EDIT",widen(sample()).c_str(),ES_MULTILINE|ES_WANTRETURN|ES_AUTOVSCROLL|WS_VSCROLL|WS_TABSTOP,2);SendMessageW(input,EM_SETLIMITTEXT,65536,0);
button=add(0,L"BUTTON",L"Calculate / inspect",BS_PUSHBUTTON|WS_TABSTOP,3);
output=add(WS_EX_CLIENTEDGE,L"EDIT",L"Results appear here.",ES_MULTILINE|ES_READONLY|ES_AUTOVSCROLL|WS_VSCROLL|WS_TABSTOP,4);
return 0;}
case WM_SIZE:{int x=LOWORD(l),y=HIWORD(l);MoveWindow(notes,20,16,max(20,x-40),86,TRUE);MoveWindow(input,20,110,max(20,x-40),155,TRUE);MoveWindow(button,20,276,190,34,TRUE);MoveWindow(output,20,324,max(20,x-40),max(20,y-344),TRUE);return 0;}
case WM_GETMINMAXINFO:{auto p=(MINMAXINFO*)l;p->ptMinTrackSize={550,550};return 0;}
case WM_COMMAND:if(LOWORD(w)==3&&HIWORD(w)==BN_CLICKED){int n=GetWindowTextLengthW(input);wstring ws(n+1,L'\0');GetWindowTextW(input,ws.data(),n+1);ws.resize(n);string s;bool ok=true;for(wchar_t c:ws){if(c>127){ok=false;break;}s+=(char)c;}try{if(!ok)throw runtime_error("Input must use ASCII syntax");string r=run(s), cr;for(char c:r){if(c=='\n')cr+='\r';cr+=c;}SetWindowTextW(output,widen(cr).c_str());}catch(exception&e){SetWindowTextW(output,widen(string("Error: ")+e.what()).c_str());}return 0;}break;
case WM_ERASEBKGND:{RECT r;GetClientRect(h,&r);FillRect((HDC)w,&r,bg);return 1;}
case WM_CTLCOLORSTATIC:case WM_CTLCOLOREDIT:{HDC dc=(HDC)w;bool plain=(HWND)l==notes;SetTextColor(dc,RGB(227,235,244));SetBkColor(dc,plain?RGB(18,24,33):RGB(30,40,52));return (LRESULT)(plain?bg:field);}
case WM_DESTROY:DeleteObject(bg);DeleteObject(field);DeleteObject(font);PostQuitMessage(0);return 0;}return DefWindowProcW(h,m,w,l);}
#ifdef DESKTOP_ENTRY
int WINAPI WinMain(HINSTANCE i,HINSTANCE,LPSTR,int show){WNDCLASSW c{};c.lpfnWndProc=wnd;c.hInstance=i;c.hCursor=LoadCursor(nullptr,IDC_ARROW);c.hbrBackground=(HBRUSH)(COLOR_WINDOW+1);c.lpszClassName=L"OfflineUtility";if(!RegisterClassW(&c))return 2;HWND h=CreateWindowW(c.lpszClassName,widen(title()).c_str(),WS_OVERLAPPEDWINDOW,CW_USEDEFAULT,CW_USEDEFAULT,760,690,nullptr,nullptr,i,nullptr);if(!h)return 2;ShowWindow(h,show);MSG msg;while(GetMessageW(&msg,nullptr,0,0)>0){if(!IsDialogMessageW(h,&msg)){TranslateMessage(&msg);DispatchMessageW(&msg);}}return (int)msg.wParam;}
#else
int main(int argc,char**argv){return entry(argc,argv);}
#endif
#else
int main(int argc,char**argv){return entry(argc,argv);}
#endif
