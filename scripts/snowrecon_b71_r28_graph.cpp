// Canonical connected subsets. Root is the first witnessed corridor lot.
// Forbid earlier siblings at each branch to avoid duplicate construction paths.
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <vector>
using namespace std;
struct Lot {double area,x,y,r,t;int seed;vector<int> edge;};
vector<Lot>a;
vector<char>ban;
long long count28[5][3];
int group28[5];
void visit(int i,int level,Lot b,vector<int> next){
 group28[level]=i;
 b.area+=a[i].area;
 b.x=min(b.x,a[i].x);b.y=min(b.y,a[i].y);b.r=max(b.r,a[i].r);b.t=max(b.t,a[i].t);
 double w=max(0.,b.r-b.x-20),h=max(0.,b.t-b.y-20);
 int reason=b.area<6000+100*M_PI-1e-4?0:(w*w+h*h<(300-1e-6)*(300-1e-6)?1:2);
 count28[level][reason]++;
 if(level==4)return;
 for(int j:a[i].edge)if(!ban[j] && find(next.begin(),next.end(),j)==next.end())next.push_back(j);
 vector<int>blocked;
 while(!next.empty()){
  int j=next.back();next.pop_back();ban[j]=1;blocked.push_back(j);
  visit(j,level+1,b,next);
 }
 for(int j:blocked)ban[j]=0;
}
int main(){
 int n;scanf("%d",&n);a.resize(n);ban.resize(n);
 for(auto &b:a){
  int l;scanf("%lf%lf%lf%lf%lf%d%d",&b.area,&b.x,&b.y,&b.r,&b.t,&b.seed,&l);
  b.edge.resize(l);for(int &x:b.edge)scanf("%d",&x);
 }
 for(int i=0;i<n;i++)if(a[i].seed){ban[i]=1;visit(i,0,{0,1e12,1e12,-1e12,-1e12,0,{}},{});}
 for(auto &row:count28)printf("%lld %lld %lld\n",row[0],row[1],row[2]);
}
