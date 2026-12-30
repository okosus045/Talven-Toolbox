#include <algorithm>
#include <cctype>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
namespace fs=std::filesystem;
struct Module{std::string name,group,path,kind,commit,purpose;};
static std::string lower(std::string s){
    for(auto &c:s) if(static_cast<unsigned char>(c)<128)c=static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return s;
}
static std::vector<std::string> split(const std::string &line){
    std::vector<std::string> v;std::stringstream ss(line);std::string s;
    while(std::getline(ss,s,'\t'))v.push_back(s);
    return v;
}
static bool safe_component(const std::string&v){
    if(v.empty()||v=="."||v=="..")return false;
    return std::all_of(v.begin(),v.end(),[](unsigned char c){return std::isalnum(c)||c=='-'||c=='_'||c=='.';});
}
static std::vector<Module> catalog(const fs::path&root){
    std::ifstream in(root/"catalog.tsv",std::ios::binary);
    if(!in)throw std::runtime_error("catalog.tsv not found; run from Toolbox root or pass --root");
    std::vector<Module> result;std::set<std::string> names;std::string line;
    while(std::getline(in,line)){
        if(!line.empty()&&line.back()=='\r')line.pop_back();
        if(line.empty())continue;
        auto f=split(line);if(f.size()!=6)throw std::runtime_error("invalid catalog row");
        if(!safe_component(f[0])||!safe_component(f[1])||
           f[2]!="modules/"+f[1]+"/"+f[0]||
           (f[3]!="cargo"&&f[3]!="cmake"&&f[3]!="python"&&f[3]!="manual")||
           f[4].size()!=40||!std::all_of(f[4].begin(),f[4].end(),[](unsigned char c){return std::isxdigit(c);})||
           !names.insert(lower(f[0])).second)throw std::runtime_error("invalid or duplicate catalog entry: "+f[0]);
        result.push_back({f[0],f[1],f[2],f[3],f[4],f[5]});
    }
    if(result.empty())throw std::runtime_error("empty catalog");
    return result;
}
static const Module& find_module(const std::vector<Module>&m,const std::string&n){
    const auto v=lower(n);
    auto it=std::find_if(m.begin(),m.end(),[&](const auto&x){return lower(x.name)==v;});
    if(it==m.end())throw std::runtime_error("unknown module: "+n);
    return *it;
}
static void row(const Module&m){std::cout<<m.name<<'\t'<<m.group<<'\t'<<m.kind<<'\t'<<m.purpose<<'\n';}
static void help(){
    std::cout<<"Talven Toolbox — source-preserving utility suite\n"
             <<"toolbox [--root DIR] list [GROUP]\n"
             <<"toolbox [--root DIR] groups\n"
             <<"toolbox [--root DIR] search TEXT\n"
             <<"toolbox [--root DIR] info MODULE\n"
             <<"toolbox [--root DIR] path MODULE\n"
             <<"toolbox [--root DIR] kind MODULE\n"
             <<"toolbox [--root DIR] check\n"
             <<"Use the build scripts to build or test a selected module explicitly.\n";
}
int main(int argc,char**argv){
    try{
        fs::path root=fs::current_path();int at=1;
        if(argc>2&&std::string(argv[1])=="--root"){root=argv[2];at=3;}
        if(at>=argc||std::string(argv[at])=="--help"||std::string(argv[at])=="help"){help();return 0;}
        auto modules=catalog(root);std::string cmd=argv[at++];int left=argc-at;
        if(cmd=="list"){
            if(left>1)throw std::runtime_error("usage: list [GROUP]");
            for(const auto&m:modules)if(left==0||m.group==argv[at])row(m);
            if(left==1&&!std::any_of(modules.begin(),modules.end(),[&](const auto& m){return m.group==argv[at];}))throw std::runtime_error("unknown group");
        }else if(cmd=="groups"&&left==0){
            std::set<std::string> groups;for(const auto&m:modules)groups.insert(m.group);
            for(const auto&g:groups)std::cout<<g<<'\t'<<std::count_if(modules.begin(),modules.end(),[&](const auto&m){return m.group==g;})<<'\n';
        }else if(cmd=="search"&&left==1){
            auto q=lower(argv[at]);if(q.empty())throw std::runtime_error("empty query");
            for(const auto&m:modules)if(lower(m.name+" "+m.group+" "+m.purpose).find(q)!=std::string::npos)row(m);
        }else if((cmd=="info"||cmd=="path"||cmd=="kind")&&left==1){
            const std::string requested=argv[at];
            const auto&m=find_module(modules,requested);
            if(cmd=="path")std::cout<<m.path<<'\n';
            else if(cmd=="kind")std::cout<<m.kind<<'\n';
            else std::cout<<m.name<<"\n"<<m.purpose<<"\nGroup: "<<m.group<<"\nBuild: "<<m.kind<<"\nPath: "<<m.path<<"\nOriginal commit: "<<m.commit<<"\n";
        }else if(cmd=="check"&&left==0){
            for(const auto&m:modules){
                const auto dir=root/m.path;
                if(!fs::is_directory(dir))throw std::runtime_error("module missing: "+m.name);
                if(m.kind=="cargo"&&!fs::is_regular_file(dir/"Cargo.toml"))throw std::runtime_error("Cargo.toml missing: "+m.name);
                if(m.kind=="cmake"&&!fs::is_regular_file(dir/"CMakeLists.txt"))throw std::runtime_error("CMakeLists.txt missing: "+m.name);
            }
            std::cout<<"Catalog verified: "<<modules.size()<<" modules available\n";
        }else throw std::runtime_error("invalid command or arguments; use --help");
        return 0;
    }catch(const std::exception&e){std::cerr<<"toolbox: "<<e.what()<<'\n';return 2;}
}
