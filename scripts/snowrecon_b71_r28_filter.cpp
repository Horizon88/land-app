// Extend the frozen enumerator at its counting hook without changing traversal.
#include <cstdio>
#include <vector>
#include <algorithm>
#include <cmath>
using namespace std;
struct Evidence {double low,high,base;int live,gap;};
vector<Evidence> detail;
long long status28[5][8];
FILE *jobs;
void record28(int *group,int level,int reason){
 if(reason<2){status28[level][reason]++;return;}
 double lo=1e10,hi=-1e10,base=1e10;int live=0,gap=0;
 int g[5]={};
 for(int j=0;j<=level;j++)g[j]=group[j]+1;
 sort(g,g+level+1);
 for(int j=0;j<=level;j++){
  auto &e=detail[g[j]-1];lo=min(lo,e.low);hi=max(hi,e.high);
  if(e.base<base){base=e.base;live=e.live;}
  gap|=e.gap;
 }
 int result=hi<lo?2:hi-lo<140?(gap?3:4):base==1e10?5:!live?6:7;
 status28[level][result]++;
 if(result==7)fwrite(g,sizeof(int),5,jobs);
}
#define main enumerate28
#include "enumerate28.inc"
#undef main
int main(int argc,char **argv){
 FILE *input=fopen(argv[1],"r"); Evidence e;
 while(fscanf(input,"%lf%lf%lf%d%d",&e.low,&e.high,&e.base,&e.live,&e.gap)==5)detail.push_back(e);
 jobs=fopen(argv[2],"wb");enumerate28();fclose(jobs);
 for(auto &row:status28){for(auto c:row)printf("%lld ",c);puts("");}
}
