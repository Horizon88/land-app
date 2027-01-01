/* Upper bound only. Ignore ownership, barriers and corner restrictions.
 * A cell on any qualifying downhill chain must have enough fall between
 * its highest reachable ancestor and its lowest reachable descendant. */
#include <stdint.h>
#include <math.h>
#include <stdlib.h>
int retain(const double *z, int h, int w, double minimum, uint8_t *keep) {
    const int n=h*w, off[]={-w-1,-w,-w+1,-1,1,w-1,w,w+1};
    uint8_t *degree=calloc(n,1), *edges=calloc(n,1);
    int *queue=malloc(n*sizeof(int));
    double *high=malloc(n*sizeof(double)), *low=malloc(n*sizeof(double));
    int count=0;
    if (!degree || !edges || !queue || !high || !low) {
        free(degree); free(edges); free(queue); free(high); free(low);
        return -1;
    }
    for(int i=w+1;i<n-w-1;i++){
        if(i%w==0 || i%w==w-1 || !isfinite(z[i])) continue;
        high[i]=low[i]=z[i];
        for(int d=0;d<8;d++){
            int j=i+off[d];
            if(j<w || j>=n-w || j%w==0 || j%w==w-1) continue;
            double delta=z[i]-z[j];
            double length=(d==0 || d==2 || d==5 || d==7)?sqrt(200.):10.;
            if(delta>=length*.2679 && delta<=length*.4664){
                edges[i]|=1<<d;
                degree[j]++;
            }
        }
    }
    for(int i=0;i<n;i++) if(edges[i] && !degree[i]) queue[count++]=i;
    for(int a=0;a<count;a++){
        int i=queue[a];
        for(int d=0;d<8;d++) if(edges[i] & (1<<d)){
            int j=i+off[d];
            if(high[i]>high[j]) high[j]=high[i];
            if(--degree[j]==0) queue[count++]=j;
        }
    }
    for(int a=count-1;a>=0;a--){
        int i=queue[a];
        for(int d=0;d<8;d++) if(edges[i] & (1<<d)){
            int j=i+off[d];
            if(low[j]<low[i]) low[i]=low[j];
        }
        keep[i]=high[i]-low[i]>=minimum;
    }
    free(degree); free(edges); free(queue); free(high); free(low);
    return 0;
}
