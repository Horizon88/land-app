// Greatest connected 15-25 degree drop on the coarse in-block lattice.
// A cell is usable only if its entire square is inside the block.
#include <algorithm>
#include <cmath>
#include <vector>
extern "C" int bound(int w, int h, const double *z, const unsigned char *inside, int *next) {
    std::vector<int> cells;
    for (int i=0;i<w*h;i++) if (inside[i]) cells.push_back(i);
    std::sort(cells.begin(),cells.end(),[&](int a,int b){return z[a]>z[b];});
    std::vector<double> best(w*h,0.);
    int low=-1;
    for (int i: cells) {
        for (int x=-1;x<=1;x++) for(int y=-1;y<=1;y++){
            const int j=i+y*w+x;
            if (!inside[j] || (x*y && (!inside[i+x] || !inside[i+y*w]))) continue;
            const double rise=z[j]-z[i],length=10*std::hypot(x,y);
            if (rise>=length*std::tan(M_PI/12) && rise<length*std::tan(25*M_PI/180)
                && rise+best[j]>best[i]) {
                best[i]=rise+best[j];
                next[i]=j;
            }
        }
        if(low<0 || best[i]>best[low])low=i;
    }
    return low;
}
