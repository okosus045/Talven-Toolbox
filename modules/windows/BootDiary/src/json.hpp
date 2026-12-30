#pragma once
#include <map>
#include <vector>
#include <string>
#include <stdexcept>
#include <cstdint>
#include <cctype>
#include <sstream>
#include <iomanip>
#include <regex>
#include <optional>
#include <fstream>
#include <filesystem>
using namespace std;
struct J {enum K{Null,Bool,Number,String,Object,Array}k=Null;string s;map<string,J>o;vector<J>a;const J&get(const string&key)const{static J z;auto i=o.find(key);return i==o.end()?z:i->second;}};
inline void append_utf8(string&out,uint32_t v){if(v<0x80)out+=char(v);else if(v<0x800){out+=char(0xc0|(v>>6));out+=char(0x80|(v&63));}else if(v<0x10000){out+=char(0xe0|(v>>12));out+=char(0x80|((v>>6)&63));out+=char(0x80|(v&63));}else{out+=char(0xf0|(v>>18));out+=char(0x80|((v>>12)&63));out+=char(0x80|((v>>6)&63));out+=char(0x80|(v&63));}}
struct Parser{const string&text;size_t p=0,nodes=0;void ws(){while(p<text.size()&&string(" \r\n\t").find(text[p])!=string::npos)p++;}char peek(){ws();return p<text.size()?text[p]:'\0';}void expect(char c){if(peek()!=c)throw runtime_error("Malformed JSON");p++;}uint32_t hex4(){uint32_t n=0;for(int i=0;i<4;i++){if(p>=text.size())throw runtime_error("Bad escape");char c=text[p++];int d=c>='0'&&c<='9'?c-'0':c>='a'&&c<='f'?c-'a'+10:c>='A'&&c<='F'?c-'A'+10:-1;if(d<0)throw runtime_error("Bad escape");n=n*16+unsigned(d);}return n;}
 string str(){expect('"');string out;while(p<text.size()){unsigned char c=text[p++];if(c=='"')return out;if(c<32)throw runtime_error("Invalid string");if(c=='\\'){if(p>=text.size())throw runtime_error("Invalid escape");c=text[p++];switch(c){case '"':case '\\':case '/':out+=char(c);break;case 'b':out+='\b';break;case 'f':out+='\f';break;case 'n':out+='\n';break;case 'r':out+='\r';break;case 't':out+='\t';break;case 'u':{uint32_t v=hex4();if(v>=0xd800&&v<=0xdbff){if(p+2>text.size()||text.substr(p,2)!="\\u")throw runtime_error("Unpaired surrogate");p+=2;auto l=hex4();if(l<0xdc00||l>0xdfff)throw runtime_error("Unpaired surrogate");v=0x10000+((v-0xd800)<<10)+(l-0xdc00);}else if(v>=0xdc00&&v<=0xdfff)throw runtime_error("Unpaired surrogate");append_utf8(out,v);break;}default:throw runtime_error("Invalid escape");}}else out+=char(c);if(out.size()>65536)throw runtime_error("JSON string limit");}throw runtime_error("Unterminated string");}
 J value(int depth=0){if(depth>32||++nodes>3000000)throw runtime_error("JSON structure limit");char c=peek();J j;if(c=='{'){j.k=J::Object;p++;if(peek()=='}'){p++;return j;}while(true){string k=str();expect(':');if(j.o.count(k))throw runtime_error("Duplicate JSON key");j.o.emplace(k,value(depth+1));if(peek()=='}'){p++;return j;}expect(',');}}if(c=='['){j.k=J::Array;p++;if(peek()==']'){p++;return j;}while(true){j.a.push_back(value(depth+1));if(peek()==']'){p++;return j;}expect(',');}}if(c=='"'){j.k=J::String;j.s=str();return j;}for(auto x:{string("null"),string("true"),string("false")})if(text.compare(p,x.size(),x)==0){p+=x.size();j.k=x=="null"?J::Null:J::Bool;j.s=x;return j;}size_t start=p;while(p<text.size()&&string("-+0123456789.eE").find(text[p])!=string::npos)p++;if(p==start||p-start>32)throw runtime_error("Invalid JSON scalar");j.k=J::Number;j.s=text.substr(start,p-start);static const regex rx("-?(0|[1-9][0-9]*)(\\.[0-9]+)?([eE][+-]?[0-9]+)?");if(!regex_match(j.s,rx))throw runtime_error("Invalid JSON number");return j;}
 J parse(){auto j=value();ws();if(p!=text.size())throw runtime_error("Trailing JSON");return j;}};
inline string quote(const string&s){ostringstream out;out<<"\"";for(unsigned char c:s){if(c=='"'||c=='\\')out<<'\\'<<char(c);else if(c<32)out<<"\\u"<<hex<<setw(4)<<setfill('0')<<int(c)<<dec;else out<<char(c);}out<<"\"";return out.str();}
inline J read_json(const filesystem::path&p,size_t limit){ifstream f(p,ios::binary);if(!f)throw runtime_error("Snapshot unavailable");string raw(limit+1,'\0');f.read(raw.data(),raw.size());raw.resize(size_t(f.gcount()));if(raw.size()>limit)throw runtime_error("Snapshot size limit exceeded");if(raw.rfind("\xef\xbb\xbf",0)==0)raw.erase(0,3);Parser parser{raw};return parser.parse();}
