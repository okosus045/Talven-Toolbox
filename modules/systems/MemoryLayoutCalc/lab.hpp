#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <map>
#include <numeric>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
#ifdef _WIN32
#include <windows.h>
#include <commdlg.h>
#endif
using namespace std;
inline double num(const string&s,double lo,double hi){size_t n=0;double x=stod(s,&n);if(n!=s.size()||!isfinite(x)||x<lo||x>hi)throw runtime_error("Invalid numeric input: use values within documented limits");return x;}
inline int integer(const string&s,int lo,int hi){double x=num(s,lo,hi);if(x!=floor(x))throw runtime_error("Expected a whole number");return int(x);}
inline void require(bool v){if(!v)throw runtime_error("Self-test failed");}
struct Spec{string name,subtitle;vector<string> labels,defaults;};
Spec spec();string calculate(const vector<string>&);void tests();
#ifdef _WIN32
wstring wide(const string&s){if(s.empty())return L"";int n=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s.data(),int(s.size()),nullptr,0);if(!n)throw runtime_error("Invalid UTF-8");wstring w(n,L'\0');MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s.data(),int(s.size()),w.data(),n);return w;}
string narrow(const wstring&w){if(w.empty())return "";int n=WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,w.data(),int(w.size()),nullptr,0,nullptr,nullptr);if(!n)throw runtime_error("Invalid text");string s(n,'\0');WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,w.data(),int(w.size()),s.data(),n,nullptr,nullptr);return s;}
vector<HWND> inputs;HWND output;HFONT font;HBRUSH bg;Spec guiSpec;
HWND control(HWND h,const wchar_t*c,const wstring&s,DWORD style,int x,int y,int w,int ht,int id=0){HWND a=CreateWindowExW(c==wstring(L"EDIT")?WS_EX_CLIENTEDGE:0,c,s.c_str(),WS_CHILD|WS_VISIBLE|style,x,y,w,ht,h,(HMENU)(INT_PTR)id,GetModuleHandleW(nullptr),nullptr);SendMessageW(a,WM_SETFONT,(WPARAM)font,TRUE);return a;}
void runGui(){try{vector<string>args;for(auto a:inputs){int n=GetWindowTextLengthW(a);if(n>4096)throw runtime_error("Input too long");wstring w(n+1,L'\0');GetWindowTextW(a,w.data(),n+1);w.resize(n);args.push_back(narrow(w));}auto r=wide(calculate(args));SetWindowTextW(output,r.c_str());}catch(const exception&e){SetWindowTextW(output,wide(string("Error: ")+e.what()).c_str());}}
LRESULT CALLBACK proc(HWND h,UINT m,WPARAM wp,LPARAM lp){switch(m){case WM_CREATE:{font=CreateFontW(-17,0,0,0,FW_NORMAL,0,0,0,DEFAULT_CHARSET,OUT_DEFAULT_PRECIS,CLIP_DEFAULT_PRECIS,CLEARTYPE_QUALITY,DEFAULT_PITCH,L"Segoe UI");bg=CreateSolidBrush(RGB(22,28,40));control(h,L"STATIC",wide(guiSpec.name),0,24,16,700,25);control(h,L"STATIC",wide(guiSpec.subtitle),0,24,48,700,24);int y=87;for(size_t i=0;i<guiSpec.labels.size();i++,y+=38){control(h,L"STATIC",wide(guiSpec.labels[i]),0,24,y+4,245,30);auto a=control(h,L"EDIT",wide(guiSpec.defaults[i]),WS_TABSTOP|ES_AUTOHSCROLL,272,y,445,29);SendMessageW(a,EM_SETLIMITTEXT,4096,0);inputs.push_back(a);}control(h,L"BUTTON",L"Calculate / Inspect",WS_TABSTOP|BS_DEFPUSHBUTTON,24,y+8,205,35,100);control(h,L"BUTTON",L"Reset",WS_TABSTOP,244,y+8,110,35,101);output=control(h,L"EDIT",L"Select inputs and calculate.",ES_READONLY|ES_MULTILINE|ES_AUTOVSCROLL|WS_VSCROLL,24,y+58,693,275);return 0;}case WM_COMMAND:if(LOWORD(wp)==100)runGui();else if(LOWORD(wp)==101){for(size_t i=0;i<inputs.size();i++)SetWindowTextW(inputs[i],wide(guiSpec.defaults[i]).c_str());SetWindowTextW(output,L"Reset.");}return 0;case WM_CTLCOLORSTATIC:SetTextColor((HDC)wp,RGB(224,235,247));SetBkColor((HDC)wp,RGB(22,28,40));return (LRESULT)bg;case WM_DESTROY:DeleteObject(font);DeleteObject(bg);PostQuitMessage(0);return 0;}return DefWindowProcW(h,m,wp,lp);}
int gui(){guiSpec=spec();WNDCLASSW c{};c.lpfnWndProc=proc;c.hInstance=GetModuleHandleW(nullptr);c.lpszClassName=L"NativeLab";c.hbrBackground=CreateSolidBrush(RGB(22,28,40));c.hCursor=LoadCursorW(nullptr,IDC_ARROW);RegisterClassW(&c);auto h=CreateWindowW(c.lpszClassName,wide(guiSpec.name).c_str(),WS_OVERLAPPED|WS_CAPTION|WS_SYSMENU|WS_MINIMIZEBOX, CW_USEDEFAULT,CW_USEDEFAULT,760,475+38*int(guiSpec.labels.size()),nullptr,nullptr,c.hInstance,nullptr);if(!h)return 1;ShowWindow(h,SW_SHOW);MSG m;while(GetMessageW(&m,nullptr,0,0)>0){if(!IsDialogMessageW(h,&m)){TranslateMessage(&m);DispatchMessageW(&m);}}DeleteObject(c.hbrBackground);return 0;}
#endif
int run(const vector<string>&v){try{if(v.size()==1&&v[0]=="--self-test"){tests();cout<<"Synthetic tests passed\n";return 0;}if(v.empty()||v[0]=="--gui"){
#ifdef _WIN32
return gui();
#else
if(!v.empty())throw runtime_error("Native GUI available on Windows");
#endif
}if((v.size()==1&&v[0]=="--help")||v.empty()){auto s=spec();cout<<s.name<<"\n"<<s.subtitle<<"\nArguments in order:\n";for(auto&x:s.labels)cout<<"  "<<x<<"\n";return 0;}if(v.size()!=spec().labels.size())throw runtime_error("Incorrect argument count. See --help");cout<<calculate(v);return 0;}catch(const exception&e){cerr<<"Error: "<<e.what()<<"\n";return 2;}}
#ifdef _WIN32
int wmain(int argc,wchar_t**argv){vector<string>v;for(int i=1;i<argc;i++)v.push_back(narrow(argv[i]));return run(v);}
#else
int main(int argc,char**argv){return run(vector<string>(argv+1,argv+argc));}
#endif
