// A coarse connected return and a straight lift from the same sampled base.
// The final CR-B solver is separate and unchanged.
#include <algorithm>
#include <cmath>
#include <numeric>
#include <vector>
using namespace std;
constexpr int N=125, W=8641;
constexpr double rad=3.141592653589793/180;
extern "C" void search(const float* grid,double X,double Y,int count,const double* pts,
                        double* out,short* paths){
    auto at=[&](double x,double y){
        int i=floor(x),j=floor(y);
        if(i<0||j<0||i+1>=W||j+1>=W)return double(NAN);
        auto p=grid+j*W+i;
        x-=i;y-=j;
        return (1-y)*((1-x)*p[0]+x*p[1])+y*((1-x)*p[W]+x*p[W+1]);
    };
    vector<double> z(N*N),gain(N*N),best(N*N);
    vector<int> idx,up(N*N,-1),run(N*N,-1);
    for(int i=0;i<N*N;i++){
        z[i]=at(X+3*(i%N),Y+3*(i/N));
        if(isfinite(z[i]))idx.push_back(i);
    }
    sort(idx.begin(),idx.end(),[&](int a,int b){return z[a]>z[b];});
    for(int i:idx){
        int x=i%N,y=i/N;
        for(int u=-1;u<=1;u++)for(int v=-1;v<=1;v++){
            if(!(u||v)||x+u<0||x+u>=N||y+v<0||y+v>=N)continue;
            int j=i+u+N*v;
            double d=z[j]-z[i],len=u*v?30*sqrt(2.):30;
            if(d>=len*tan(15*rad)&&d<len*tan(25*rad)&&d+gain[j]>gain[i]){
                gain[i]=d+gain[j];up[i]=j;
            }
            if(d>0&&d<len*tan(35*rad)&&best[j]>best[i]){best[i]=best[j];run[i]=j;}
        }
        if(gain[i]>=best[i]){best[i]=gain[i];run[i]=-1;}
    }
    for(int b=0;b<count;b++,out+=14,paths+=512){
        double x=pts[2*b],y=pts[2*b+1],h=at(x,y);
        int start=lround((x-X)/3)+N*lround((y-Y)/3);
        out[0]=h;out[1]=best[start];out[2]=-1;out[3]=-1;out[4]=1e6;
        if(!isfinite(h))continue;
        int k=0,i=start;
        while(run[i]>=0&&k<510){paths[k++]=i;i=run[i];}
        out[5]=k;
        double low=z[i],high=low;
        while(i>=0&&k<511){paths[k++]=i;high=z[i];i=up[i];}
        out[6]=k;out[7]=low;out[8]=high;
        if(i>=0){out[6]=-1;continue;}
        // Maximum sampled elevation spread in the interpolation halos.
        for(int j=0;j<16;j++){
            double a=2*rad*180*j/16;
            for(int p:{paths[int(out[5])],paths[k-1]}){
                double v=at(X+3*(p%N)+1.8*cos(a),Y+3*(p/N)+1.8*sin(a));
                if(isfinite(v)){low=min(low,v);high=max(high,v);}
            }
        }
        out[9]=high-low;
        for(int j=0;j<24;j++){
            double u=cos(j*15*rad),v=sin(j*15*rad),prev=h,cross=0;
            for(int l=0;l<=40;l++){
                double a=x+3*l*u,b=y+3*l*v,t=at(a,b),d=t-h;
                double side=abs(at(a-v,b+u)-at(a+v,b-u));
                if(!isfinite(side)||!isfinite(t)||t<prev||t-prev>30*tan(30*rad))break;
                cross=max(cross,side);prev=t;
                if(l<10)continue;
                out[2]=max(out[2],d);
                if(d<80||d<30*l*tan(8*rad)||d>30*l*tan(27*rad))continue;
                out[4]=min(out[4],atan(cross/20)/rad);
                if(cross<=20*tan(8*rad)&&d>out[3]){
                    out[3]=d;out[10]=l*30;out[11]=j*15;out[12]=atan(cross/20)/rad;out[13]=t;
                }
            }
        }
    }
}
