// Necessary drop bound only. Allow all private-centre edges including those
// crossing holes. The pinned S2-P implementation checks the exact edges.
#include <algorithm>
#include <cmath>
struct Bound {
    int width, size;
    const float *z;
    const unsigned char *mask;
    float *low;
    float visit(int i) {
        if (std::isfinite(low[i])) return low[i];
        float best = z[i];
        for (int dy=-1;dy<=1;dy++) for(int dx=-1;dx<=1;dx++){
            int j=i+dy*width+dx;
            if(!mask[j]) continue;
            double pitch=(double(z[i])-z[j])/(dx*dy?std::sqrt(200.):10.);
            if(pitch>=0.2679491 && pitch<=0.4663078) best=std::min(best,visit(j));
        }
        return low[i]=best;
    }
};
extern "C" void bound(int width,int count,const float *z,const unsigned char *mask,float *low){
    Bound b{width,count,z,mask,low};
    for(int i=0;i<count;i++) if(mask[i]) b.visit(i);
}
