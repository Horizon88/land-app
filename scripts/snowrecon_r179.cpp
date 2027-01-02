// Heights in centimetres. A path cannot jump a void, even at a corner.
#include <algorithm>
#include <cmath>
#include <vector>
#include <cstdint>
using namespace std;
static constexpr int hole = INT32_MIN;

extern "C" void descent(const int* h, int w, int n, int* result) {
    int low=INT32_MAX, high=hole;
    for (int i=0;i<n;i++) if (h[i]!=hole) {
        low=min(low,h[i]); high=max(high,h[i]);
    }
    if (high==hole) return;
    vector<int> head(high-low+1,-1), next(n), stack;
    vector<uint8_t> seen(n);
    for(int i=n-1;i>=0;--i) if(h[i]!=hole) {
        int& first=head[h[i]-low];
        next[i]=first; first=i;
    }
    // First flood to reach a pixel starts from its highest possible source.
    // Equal elevations propagate in the same flood, including plateaus.
    result[0]=-1;
    for(int z=high;z>=low;--z) {
        if(z-low<=result[0]) break;
        for(int src=head[z-low];src>=0;src=next[src]) {
            if(seen[src]) continue;
            stack.push_back(src); seen[src]=1;
            while(!stack.empty()) {
                int u=stack.back(); stack.pop_back();
                if(z-h[u]>result[0]) {
                    result[0]=z-h[u];result[1]=src;result[2]=u;
                }
                int x=u%w;
                for(int dy=-1;dy<=1;dy++) for(int dx=-1;dx<=1;dx++) {
                    int v=u+dy*w+dx;
                    if(x+dx<0||x+dx>=w||v<0||v>=n||seen[v]||h[v]==hole||h[v]>h[u]) continue;
                    if(dx&&dy&&(h[u+dx]==hole||h[u+dy*w]==hole)) continue;
                    seen[v]=1;stack.push_back(v);
                }
            }
        }
    }
}
static bool clear(const int* h,int w,int a,int b) {
    int dx=b%w-a%w,dy=b/w-a/w,sx=dx>0?1:-1,sy=dy>0?w:-w;
    dx=abs(dx);dy=abs(dy);
    int ix=0,iy=0;
    while(ix<dx||iy<dy) {
        int test=(2*ix+1)*dy-(2*iy+1)*dx;
        if(!test&&(h[a+sx]==hole||h[a+sy]==hole))return false;
        if(test<=0){a+=sx;++ix;}
        if(test>=0){a+=sy;++iy;}
        if(h[a]==hole)return false;
    }
    return true;
}
// Samples are sorted by height. Report a witness or the largest gain
// among clear chords in the length and angle bands.
extern "C" void lift(const int* h,int w,const int* id,const double* x,const double* y,int count,double* out) {
    double low=tan(8*acos(-1)/180), high=tan(27*acos(-1)/180);
    out[0]=-1;
    for(int a=0;a<count;++a) {
        for(int b=count-1;b>a;--b) {
            double gain=(h[id[b]]-h[id[a]])/100.;
            if(gain<=out[0]||gain<300*low)break;
            double dx=x[b]-x[a],dy=y[b]-y[a],dd=dx*dx+dy*dy;
            if(dd<90000||dd>1440000||gain*gain<dd*low*low||gain*gain>dd*high*high)continue;
            if(!clear(h,w,id[a],id[b]))continue;
            out[0]=gain;out[1]=sqrt(dd);out[2]=id[a];out[3]=id[b];
            if(gain>=80)return;
        }
    }
}
