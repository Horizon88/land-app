// Exact longest paths on a directed acyclic graph of ten-metre chords.
// A label is dominated only if a better route can use every continuation.
#include <algorithm>
#include <cmath>
#include <vector>
using namespace std;
struct Label {
    double drop;
    int balance, tail, lock, dir, parent;
};
struct Trace { int vertex, parent; };
extern "C" int solve(int n, int w, const double* z, const unsigned short* edges,
                     const int* order, int count, int share, int breaks, int lower,
                     int* output, double* credit) {
    const int dx[]={5,4,3,0,-3,-4,-5,-4,-3,0,3,4};
    const int dy[]={0,3,4,5,4,3,0,-3,-4,-5,-4,-3};
    auto rise=[](int deg){return 10*tan(deg*acos(-1)/180);};
    double low=rise(lower), high=rise(40-lower), a=rise(15), b=rise(25);
    vector<vector<Label>> work(n);
    vector<Trace> history;
    int winner=-1;
    *credit=0;
    for(int i=0;i<count;++i){
        int v=order[i];
        auto states=std::move(work[v]);
        states.push_back({0,0,0,0,-1,-1});
        for(int d=0;d<12;++d){
            if(!(edges[v] & (1<<d))) continue;
            int u=v+dy[d]*w+dx[d];
            double h=z[v]-z[u];
            if(!(h>=low && h<high)) continue;
            bool in=h>=a && h<b;
            for(auto s:states){
                bool turn=s.dir>=0 && d!=s.dir;
                if(turn && (s.lock || dx[d]*dx[s.dir]+dy[d]*dy[s.dir]<18)) continue;
                if(!in && (s.dir<0 || s.tail>=breaks)) continue;
                Label t{s.drop+(in?h:0),s.balance+(in?10:0)-share,in?0:s.tail+1,
                        turn?2:max(0,s.lock-1),breaks?d:-1,s.parent};
                auto &dest=work[u];
                auto beats=[](Label x,Label y){
                    return x.dir==y.dir && x.drop>=y.drop && x.balance>=y.balance &&
                           x.tail<=y.tail && x.lock<=y.lock;
                };
                if(any_of(dest.begin(),dest.end(),[&](Label x){return beats(x,t);}))continue;
                dest.erase(remove_if(dest.begin(),dest.end(),[&](Label x){return beats(t,x);}),dest.end());
                if(output){
                    t.parent=history.size();
                    history.push_back({v,s.parent});
                }
                dest.push_back(t);
                if(t.balance>=0 && t.drop>*credit){
                    *credit=t.drop;
                    if(output){
                        winner=history.size();
                        history.push_back({u,t.parent});
                    }
                }
            }
        }
    }
    int len=0;
    for(int i=winner;i>=0;i=history[i].parent)output[len++]=history[i].vertex;
    return len;
}

// Flood the exact same four-connected mask as scipy.ndimage.label.
// The scratch membership copy may be marked in place.
extern "C" double span(const double* z, unsigned char* mask, int w, int n) {
    vector<int> stack;
    double best=0;
    for(int j=0;j<n;++j) {
        if(!mask[j]) continue;
        double hi=z[j],lo=hi;
        stack.push_back(j);
        mask[j]=0;
        while(!stack.empty()) {
            int i=stack.back();
            stack.pop_back();
            hi=max(hi,z[i]);
            lo=min(lo,z[i]);
            for(int k : {i-1,i+1,i-w,i+w}) {
                if(k<0 || k>=n || !mask[k])continue;
                if(abs(i-k)==1 && i/w!=k/w)continue;
                mask[k]=0;
                stack.push_back(k);
            }
        }
        best=max(best,hi-lo);
    }
    return best;
}
