// Directed 10 m D8 search. Memoize the lowest reachable terminal per cell.
// The mask and the floor never enter the return graph.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>
struct Search {
    const float *z;
    int w,h;
    int *next;
    std::vector<int> end;
    std::vector<float> length,up,steep;
    Search(const float *dem,int width,int height,int *links):
        z(dem),w(width),h(height),next(links),end(w*h,-1),length(w*h),up(w*h,-1),steep(w*h,-1){}
    bool valid(int i) const {
        return i>=w && i<(h-1)*w && i%w && i%w<w-1 && std::isfinite(z[i]);
    }
    void descend(int i){
        if(end[i]>=0)return;
        end[i]=i;
        next[i]=-1;
        for(int y=-1;y<=1;y++)for(int x=-1;x<=1;x++){
            int j=i+y*w+x;
            if(!(z[i]>z[j]) || !valid(j))continue;
            double l=x*y?std::sqrt(200.):10.;
            double pitch=(z[i]-z[j])/l;
            if(pitch<0.2679491924311227 || pitch>0.4663076581549986)continue;
            if(x*y && (!valid(i+x)||!valid(i+y*w)))continue;
            descend(j);
            if(z[end[j]]<z[end[i]] || (z[end[j]]==z[end[i]] && length[j]+l<length[i])){
                end[i]=end[j]; next[i]=j; length[i]=length[j]+l;
            }
        }
    }
    // An unrestricted upper bound prunes impossible starts. Exact 500 m
    // coverage is verified by upper74 on surviving starts.
    void climb(int i){
        if(up[i]>=0)return;
        up[i]=steep[i]=0;
        for(int y=-1;y<=1;y++)for(int x=-1;x<=1;x++){
            int j=i+y*w+x;
            if(!(z[j]>z[i]) || !valid(j))continue;
            climb(j);
            double pitch=(z[j]-z[i])/(x*y?std::sqrt(200.):10.);
            if(pitch>=0.4663076581549986 && pitch<=1.)
                steep[i]=std::max(steep[i],steep[j]+(z[j]-z[i]));
            up[i]=std::max(up[i],std::max(steep[i],up[j]));
        }
    }
};
extern "C" void scan(const float *z,int w,int h,double threshold,int *next,int *sink,int *stats){
    Search s(z,w,h,next);
    for(int i=0;i<w*h;i++){
        if(!s.valid(i))continue;
        s.descend(i);
        if(next[i]<0)continue;
        stats[0]++;
        if(z[i]-z[s.end[i]]<threshold)continue;
        stats[1]++;
        s.climb(i);
        if(s.up[i]<50)continue;
        stats[2]++;
        sink[i]=s.end[i];
    }
}
extern "C" void upper74(const float *z,int w,int h,int top,double *result){
    int cy=top/w,cx=top%w;
    double best[10201];
    std::fill(best,best+10201,-1.);
    best[5100]=0;
    std::vector<int> queue{top};
    result[0]=z[top];result[1]=0;
    while(!queue.empty()){
        int i=queue.back();queue.pop_back();
        int dy=i/w-cy,dx=i%w-cx,k=5100+dy*101+dx;
        for(int y=-1;y<=1;y++)for(int x=-1;x<=1;x++){
            if((dy+y)*(dy+y)+(dx+x)*(dx+x)>2500)continue;
            int j=i+y*w+x;
            if(j<0||j>=w*h||std::abs(i%w-j%w)>1||!(z[j]>z[i])||!std::isfinite(z[j]))continue;
            double drop=double(z[j])-z[i],pitch=drop/(x*y?std::sqrt(200.):10.);
            double value=pitch>=0.4663076581549986 && pitch<=1.?best[k]+drop:0.;
            int target=k+101*y+x;
            if(best[target]>=value)continue;
            best[target]=value;
            result[0]=std::max(result[0],double(z[j]));
            result[1]=std::max(result[1],value);
            queue.push_back(j);
        }
    }
}
