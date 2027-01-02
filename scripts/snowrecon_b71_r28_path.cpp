// Eight-neighbour shortest path with a strict edge cap, or minimum bottleneck
// for evidence when no capped connection exists. A diagonal's midpoint must
// also satisfy the native profile test. No missing vertex can carry a path.
#include <cmath>
#include <vector>
#include <queue>
#include <algorithm>
#include <functional>
using namespace std;
extern "C" int route28(int w,int n,const int *at,const int *pix,const double *x,const double *y,
 const double *z,const int *start,const int *end,const double *s,const double *t,
 const unsigned char *blocked,double limit,int *path){
 using Item=pair<double,int>;
 priority_queue<Item,vector<Item>,greater<Item>> q;
 vector<double>d(n+1,INFINITY);
 vector<int>pred(n+1,-1);
 auto relax=[&](int i,int j,double length,double slope){
   double old=i<0?0:d[i];
   if(!isfinite(slope)||(limit>0&&slope>limit))return;
   double cost=limit>0?old+length:max(old,slope);
   if(cost<d[j]){d[j]=cost;pred[j]=i;q.push({cost,j});}
 };
 for(int j=0;j<4;j++)if(start[j]>=0)relax(-1,start[j],s[2*j],s[2*j+1]);
 while(!q.empty()){
  auto [cost,i]=q.top();q.pop();
  if(cost>d[i])continue;
  if(i==n){
   int size=0;
   for(int j=pred[n];j>=0;j=pred[j])path[size++]=j;
   reverse(path,path+size);return size;
  }
  for(int j=0;j<4;j++)if(end[j]==i)relax(i,n,t[2*j],t[2*j+1]);
  int dir=0;
  for(int dy=-1;dy<=1;dy++)for(int dx=-1;dx<=1;dx++){
   if(!dx&&!dy)continue;
   if(blocked[i]&(1<<dir++))continue;
   int j=at[pix[i]+dy*w+dx];if(j<0)continue;
   double m=hypot(x[i]-x[j],y[i]-y[j]);
   double rise=abs(z[pix[i]]-z[pix[j]]);
   if(m>1){
    double mid=(z[pix[i]]+z[pix[j]]+z[pix[i]+dx]+z[pix[i]+dy*w])/4;
    rise=2*max(abs(mid-z[pix[i]]),abs(mid-z[pix[j]]));
   }
   relax(i,j,m,rise/m);
  }
 }
 return 0;
}
