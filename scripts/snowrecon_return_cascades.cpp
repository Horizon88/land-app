// Global D8 downhill DAG. 200 x 200 tiles have explicit cross-node neighbors.
#include <algorithm>
#include <array>
#include <cmath>
#include <fstream>
#include <iostream>
#include <vector>
#include <sys/mman.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdexcept>
using namespace std;
constexpr int N=200, S=N*N;
using Neighbors=array<int,9>;
vector<Neighbors> tiles;
const float *z;
const unsigned char *band;
vector<unsigned char> direction;
vector<int> endcell;
template<class T> const T* mapped(const char *file, size_t size) {
 int fd=open(file,O_RDONLY);
 if(fd<0 || lseek(fd,0,SEEK_END)!=size*sizeof(T)) throw runtime_error(file);
 void *base=mmap(nullptr,size*sizeof(T),PROT_READ,MAP_PRIVATE,fd,0);
 close(fd);
 if(base==MAP_FAILED) throw runtime_error(file);
 return static_cast<const T*>(base);
}
int step(int i,int dx,int dy) {
 int x=i%N+dx,y=i%S/N+dy;
 if(unsigned(x)<N && unsigned(y)<N) return i+dx+N*dy;
 int t=tiles[i/S][4+(x>=N)-(x<0)+3*((y>=N)-(y<0))];
 return t<0?-1:t*S+(y+N)%N*N+(x+N)%N;
}
int edge(int i,int d){
 int x=d%3-1,y=d/3-1;
 if(x && y){
  int a=step(i,x,0),b=step(i,0,y);
  if(a<0||b<0||!band[a]||!band[b]) return -1;
 }
 return step(i,x,y);
}
double pitch(int i,int j,int d) {
 return (double(z[i])-z[j])/(d%2?10.:sqrt(200.));
}
constexpr double p15=0.2679491924311227,p25=0.4663076581549986;
int descent(int i) {
 if(direction[i]!=255)return endcell[i];
 int best=i;direction[i]=4;
 for(int d=0;d<9;d++){
  if(d==4)continue;
  int j=edge(i,d);
  if(j<0||band[j]!=1)continue;
  double g=pitch(i,j,d);
  if(g<p15||g>p25)continue;
  int b=descent(j);
  if(z[b]<z[best]){best=b;direction[i]=d;}
 }
 return endcell[i]=best;
}
// Directed ascent from the start, without an intervening flat or downhill gap.
struct Visit {int i,x,y;};
vector<Visit> queueCells;
int upper(int top,int &steep){
 static int seen[101][101]={};
 queueCells.clear();queueCells.push_back({top,0,0});
 int high=top;steep=0;
 for(size_t k=0;k<queueCells.size();k++){
  auto v=queueCells[k];
  for(int d=0;d<9;d++){
   int x=v.x+d%3-1,y=v.y+d/3-1;
   if(d==4||x*x+y*y>2500||seen[y+50][x+50]==top+1)continue;
   int j=edge(v.i,d);
   if(j<0||(band[j]!=2&&band[j]!=3))continue;
   double g=pitch(j,v.i,d);
   if(g<p25||g>1)continue;
   seen[y+50][x+50]=top+1;
   queueCells.push_back({j,x,y});
   if(z[j]>z[high])high=j;
   steep+=band[j]==3;
  }
 }
 return high;
}
int main(){
 ifstream in("neighbors");
 Neighbors a;
 while(in>>a[0]){
  for(int j=1;j<9;j++) if(!(in>>a[j]))return 2;
  tiles.push_back(a);
 }
 int n=tiles.size()*S;
 if(!n)return 0;
 z=mapped<float>("z",n);band=mapped<unsigned char>("zone",n);
 direction.assign(n,255);endcell.resize(n);
 int returns=0,kept=0;
 for(int i=0;i<n;i++){
  if(band[i]!=1)continue;
  int b=descent(i);
  if(double(z[i])-z[b]<150)continue;
  returns++;
  int steep,h=upper(i,steep);
  if(double(z[h])-z[i]<50)continue;
  kept++;
  cout<<h<<' '<<steep<<' '<<queueCells.size()-1;
  for(int j=i;;j=edge(j,direction[j])){
   cout<<' '<<j;
   if(j==b)break;
  }
  cout<<'\n';
 }
 cerr<<returns<<" starts with return, "<<kept<<" with upper terrain\n";
}
