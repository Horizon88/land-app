// Reverse flood from all station connectors. Flat runout cycles are visited once.
// Then propagate strictly increasing in-band heights to a fixed point.
#include <cmath>
#include <vector>
extern "C" int connected(int n, int w, const double *z, const unsigned int *edges,
                         int *runout, int *line, double *drop) {
    const int d[]={5,4+3*w,3+4*w,5*w,-3+4*w,-4+3*w,-5,-4-3*w,-3-4*w,-5*w,3-4*w,4-3*w,1,w,-1,-w,w+1,w-1,-w-1,1-w};
    const double rad=std::acos(-1)/180;
    const double low=10*std::tan(15*rad), high=10*std::tan(25*rad), limit=10*std::tan(35*rad);
    std::vector<int> queue;
    for(int i=0;i<n;i++) if(runout[i]==-2) queue.push_back(i);
    for(size_t j=0;j<queue.size();j++) {
        int u=queue[j];
        for(int k=0;k<20;k++) if(edges[u]&(1<<k)) {
            int v=u+d[k];
            if(runout[v]==-1 && z[v]>=z[u] && z[v]-z[u]<limit*(k<12?1.0:k<16?0.2:std::sqrt(8.)/10)) {
                runout[v]=u;
                queue.push_back(v);
            }
        }
    }
    int best=-1;
    std::vector<double> bottom(z,z+n);
    std::vector<bool> waiting(n,true);
    for(size_t j=0;j<queue.size();j++) {
        int u=queue[j]; waiting[u]=false;
        for(int k=0;k<12;k++) if(edges[u]&(1<<k)) {
            int v=u+d[k];
            double dz=z[v]-z[u];
            if(dz>=low && dz<high && bottom[u]<bottom[v]) {
                bottom[v]=bottom[u]; line[v]=u;
                if(z[v]-bottom[v]>*drop) { *drop=z[v]-bottom[v]; best=v; }
                if(!waiting[v]) { waiting[v]=true; queue.push_back(v); }
            }
        }
    }
    return best;
}
