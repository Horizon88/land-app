// Same directed edges and inequalities as snowrecon_crb.cpp. Instead of
// flooding from each connector, propagate reachable peaks downhill once.
// All runout propagation includes the legal band, so a path's start peak
// can be propagated to its end before testing reachability from a station.
#include <algorithm>
#include <cmath>
#include <vector>
extern "C" void drops(int n,int w,const double *z,const unsigned *edges,
                      const int *nodes,int count,double *out){
    const int d[]={5,4+3*w,3+4*w,5*w,-3+4*w,-4+3*w,-5,-4-3*w,-3-4*w,-5*w,3-4*w,4-3*w,1,w,-1,-w,w+1,w-1,-w-1,1-w};
    const double rad=std::acos(-1)/180;
    const double low=10*std::tan(15*rad), high=10*std::tan(25*rad), limit=10*std::tan(35*rad);
    std::vector<double> peak(z,z+n);
    std::vector<int> q;
    // Nodes are ordered highest first. Read edges in the same direction
    // as the reference, even if an edge mask is asymmetric at a seam.
    for(int j=0;j<count;j++){
        int u=nodes[j];
        for(unsigned bits=edges[u]&4095;bits;bits&=bits-1){
            int v=u+d[__builtin_ctz(bits)];
            double rise=z[v]-z[u];
            if(rise>=low && rise<high)peak[u]=std::max(peak[u],peak[v]);
        }
        out[u]=peak[u]-z[u];
        if(out[u]>0)q.push_back(u);
    }
    // Forward reachable maxima through non-increasing legal runout.
    // Equal-height cycles require a fixed point.
    std::vector<bool> waiting(n,false);
    for(int u:q)waiting[u]=true;
    for(size_t j=0;j<q.size();j++){
        int v=q[j];waiting[v]=false;
        for(int k=0;k<20;k++){
            int u=v-d[k];
            if(u<0 || u>=n || !(edges[u]&(1u<<k)) || out[u]>=out[v])continue;
            if(z[v]>=z[u] && z[v]-z[u]<limit*(k<12?1.0:k<16?0.2:std::sqrt(8.)/10)){
                out[u]=out[v];
                if(!waiting[u]){waiting[u]=true;q.push_back(u);}
            }
        }
    }
}
