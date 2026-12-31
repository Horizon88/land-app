// Directed pitch-band search. A strict drop makes the graph acyclic.
#include <algorithm>
#include <cmath>
#include <vector>

extern "C" void paths(int h,int w,const float* z,const float* floor,int* next,int* end,int* up,int* join,float* distance) {
 const int N=w*h;
 std::vector<int> order;
 std::vector<unsigned char> band(N);
 for(int i=w+1;i<N-w-1;i++){
   if(i%w==0||i%w==w-1||!(z[i]>=floor[i]))continue;
   const double s=std::hypot(z[i+1]-z[i-1],z[i+w]-z[i-w])/20;
   band[i]=s>=std::tan(M_PI/12)&&s<=std::tan(25*M_PI/180);
   order.push_back(i);
   next[i]=end[i]=up[i]=i;
 }
 std::sort(order.begin(),order.end(),[z](int a,int b){return z[a]==z[b]?a<b:z[a]<z[b];});
 for(int i:order){
   if(!band[i])continue;
   for(int dy=-1;dy<=1;dy++)for(int dx=-1;dx<=1;dx++){
    int j=i+dy*w+dx;
    if(!band[j]||z[j]>=z[i]||z[end[j]]>=z[end[i]])continue;
    if(dx&&dy&&(end[i+dx]<0||end[i+dy*w]<0))continue;
    double d=(z[i]-z[j])/(dx&&dy?14.142135623730951:10);
    if(d>=std::tan(M_PI/12)&&d<=std::tan(25*M_PI/180)){
      next[i]=j;end[i]=end[j];
    }
   }
 }
 // Follow a continuous 25-45 degree run, allowing a directly climbing
 // approach. Total plan length including the steep run cannot exceed 500 m.
 std::vector<float> length(N);
 for(auto it=order.rbegin();it!=order.rend();++it){
   int i=*it;
   for(int dy=-1;dy<=1;dy++)for(int dx=-1;dx<=1;dx++){
    int j=i+dy*w+dx;
    if(up[j]<0||z[j]<=z[i]||z[up[j]]<=z[up[i]])continue;
    if(dx&&dy&&(end[i+dx]<0||end[i+dy*w]<0))continue;
    double d=(z[j]-z[i])/(dx&&dy?14.142135623730951:10);
    float step=dx&&dy?14.14213562f:10.f;
    if(d>=std::tan(25*M_PI/180)&&d<=1&&length[j]+step<=500){
     up[i]=up[j];length[i]=length[j]+step;
    }
   }
   if(z[up[i]]-z[i]>=50){join[i]=i;distance[i]=length[i];}
   for(int dy=-1;dy<=1;dy++)for(int dx=-1;dx<=1;dx++){
    int j=i+dy*w+dx;
    if(join[j]<0||z[j]<=z[i])continue;
    if(dx&&dy&&(end[i+dx]<0||end[i+dy*w]<0))continue;
    float step=dx&&dy?14.14213562f:10.f;
    if(z[j]-z[i]>step||distance[j]+step>500||distance[j]+step>=distance[i])continue;
    join[i]=join[j];distance[i]=distance[j]+step;
   }
 }
}
