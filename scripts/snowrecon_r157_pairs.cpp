// Ascending elevations. Bound each row by its largest possible rise.
#include <cmath>
struct Point { double x,y,z; };
extern "C" void highest(const Point *a,int n,const Point *b,int m,double best,int *pair) {
    for(int i=0;i<n && b[m-1].z-a[i].z>best;++i) {
        for(int j=m-1;j>=0 && b[j].z-a[i].z>best;--j) {
            double x=b[j].x-a[i].x,y=b[j].y-a[i].y,d=x*x+y*y;
            if(d>=90000 && d<=1440000){
                pair[0]=i; pair[1]=j; best=b[j].z-a[i].z; break;
            }
        }
    }
}
