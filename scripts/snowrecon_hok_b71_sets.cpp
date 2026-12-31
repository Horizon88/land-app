// Stream connected induced sets without materialising the full frontier.
// The first lot is the lowest index. A sibling cannot reintroduce an earlier choice.
#include <algorithm>
#include <array>
#include <cstdio>
#include <vector>
#include <cmath>
#include <iostream>
using namespace std;
struct Lot {
    double area,lo,hi,x,y,u,v;
    int code; bool near;
    vector<int> adj;
    struct Term { vector<int> rest; double deduction; };
    vector<Term> overlaps;
};
vector<Lot> lots;
vector<int> frontier;
vector<bool> marked;
long long counts[1700][6][4];
int path[5];
double cutoff;
FILE *queueFile,*edgeFile;
void walk(int start,int n, double area,double lo,double hi,double x,double y,double u,double v) {
    const int end=frontier.size();
    for(int j=start;j<end;j++){
        int i=frontier[j];
        const Lot& p=lots[i];
        path[n]=i;
        double a=area+p.area,l=min(lo,p.lo),h=max(hi,p.hi),w=min(x,p.x),s=min(y,p.y),e=max(u,p.u),t=max(v,p.v);
        double overlap=0;
        for(const auto& term:p.overlaps){
            bool present=true;
            for(int v:term.rest) if(find(path,path+n,v)==path+n){present=false;break;}
            if(present) overlap+=term.deduction;
        }
        
        a-=overlap;
        double dx=max(0.,e-w-20),dy=max(0.,t-s-20);
        int status=a<30000?0:dx*dx+dy*dy<90000?1:h-l<145?2:3;
        counts[p.code][n+1][status]++;
        if(status==3 && h-l>=cutoff && p.near){
            fill(path+n+1,path+5,-1);
            static long long written=0; if(++written>50000000) return std::abort(); fwrite(path,sizeof(int),5,queueFile);
        }
        if(n==4)continue;
        for(int b:p.adj) if(!marked[b]){marked[b]=true;frontier.push_back(b);}
        walk(j+1,n+1,a,l,h,w,s,e,t);
        while(frontier.size()>end){marked[frontier.back()]=false;frontier.pop_back();}
    }
}
int main(int argc,char** argv){
    int size;
    cin>>size>>cutoff;
    lots.resize(size); marked.resize(size);
    for(auto& p:lots){
        int n;
        cin>>p.code>>p.near>>p.area>>p.lo>>p.hi>>p.x>>p.y>>p.u>>p.v>>n;
        p.adj.resize(n);
        for(int& i:p.adj)cin>>i;
    }
    int len; double a;
    while(cin>>len>>a){
        vector<int> group(len);
        for(int& i:group)cin>>i;
        for(int i:group){
            vector<int> rest;
            for(int j:group)if(j!=i)rest.push_back(j);
            lots[i].overlaps.push_back({rest,a});
        }
    }
    queueFile=fopen(argv[1],"wb");edgeFile=fopen(argv[2],"wb");
    for(int k=0;k<size;k++){
        marked[k]=true;
        frontier.push_back(k);
        walk(0,0,0,1e20,-1e20,1e20,1e20,-1e20,-1e20);
        frontier.clear();
    }
    for(int c=0;c<1700;c++)for(int n=1;n<=5;n++)for(int s=0;s<4;s++)
        if(counts[c][n][s])cout<<c<<" "<<n<<" "<<s<<" "<<counts[c][n][s]<<"\n";
    fclose(queueFile);fclose(edgeFile);
}
