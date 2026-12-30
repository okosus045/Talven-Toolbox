#include "lab.hpp"
Spec spec(){return {"BuildTimeBreakdown","Inspect selected local CSV timing log (stage,seconds).",{"Absolute local CSV path"},{"C:\\build\\timing.csv"}};}
struct Summary{map<string,double> stages;double total=0;size_t rows=0;};
Summary parse(istream&in){Summary s;string line;size_t bytes=0;while(getline(in,line)){bytes+=line.size()+1;if(bytes>1024*1024||line.size()>256||s.rows>=10000)throw runtime_error("Input bounds exceeded");if(!line.empty()&&line.back()=='\r')line.pop_back();if(line.empty())continue;if(s.rows==0&&line=="stage,seconds")continue;auto p=line.find(',');if(p==string::npos||line.find(',',p+1)!=string::npos)throw runtime_error("Expected stage,seconds; no quoted fields");auto name=line.substr(0,p);if(name.empty()||name.size()>64||name.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 _-.")!=string::npos)throw runtime_error("Use only generic stage labels (ASCII); paths not accepted");double n=num(line.substr(p+1),0,1e9);s.stages[name]+=n;s.total+=n;s.rows++;}if(!in.eof())throw runtime_error("Input read failed");if(!s.rows)throw runtime_error("No timed rows");return s;}
string calculate(const vector<string>&a){namespace fs=filesystem;auto p=fs::u8path(a[0]);if(!p.is_absolute()||(p.has_root_name()&&p.root_name().u8string().size()>2))throw runtime_error("Choose an absolute local path");for(auto q=p;;q=q.parent_path()){
#ifdef _WIN32
DWORD attr=GetFileAttributesW(q.c_str());if(attr==INVALID_FILE_ATTRIBUTES||(attr&FILE_ATTRIBUTE_REPARSE_POINT))throw runtime_error("Missing or reparse path");
#endif
auto st=fs::symlink_status(q);if(fs::is_symlink(st)||!fs::exists(st))throw runtime_error("Missing or linked path");if(q==q.root_path())break;}
#ifdef _WIN32
if(GetDriveTypeW(p.root_path().c_str())==DRIVE_REMOTE)throw runtime_error("Remote drive not accepted");
#endif
if(!fs::is_regular_file(p)||fs::file_size(p)>1024*1024)throw runtime_error("Expected a regular CSV <=1 MiB");
ifstream in(p,ios::binary);if(!in)throw runtime_error("Cannot open log");string data(1024*1024+1,'\0');in.read(data.data(),data.size());if(in.gcount()>1024*1024||in.bad())throw runtime_error("Log exceeds limit or read failed");data.resize(size_t(in.gcount()));istringstream parsed(data);auto s=parse(parsed);vector<pair<string,double>>v(s.stages.begin(),s.stages.end());sort(v.begin(),v.end(),[](auto&a,auto&b){return a.second>b.second;});ostringstream o;o<<fixed<<setprecision(3)<<"Rows: "<<s.rows<<"\nSum of timed work: "<<s.total<<" s (not elapsed wall time if parallel)\n";for(auto&x:v)o<<x.first<<": "<<x.second<<" s ("<<(s.total?x.second/s.total*100:0)<<"%)\n";return o.str();}
void tests(){istringstream x("stage,seconds\ncompile,2.5\nlink,1\ncompile,0.5\n");auto r=parse(x);require(r.rows==3&&r.total==4&&r.stages["compile"]==3);bool rejected=false;try{istringstream b("a,-1");parse(b);}catch(const runtime_error&){rejected=true;}require(rejected);}
