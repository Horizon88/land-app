// Run 145's connected frontier enumeration. New lots precede existing lots,
// so a root outside the new prefix can never produce a new combination.
#include <algorithm>
#include <array>
#include <iostream>
#include <vector>
using namespace std;
vector<vector<int>> edges;
vector<double> area;
vector<int> banned;
array<int,5> group;
long long countAll, under;
void visit(vector<int> next, int depth) {
    for (size_t j=0; j<next.size(); ++j) {
        int i=next[j];
        ++banned[i];
        group[depth]=i;
        auto row=group;
        sort(row.begin(),row.begin()+depth+1);
        double total=0;
        for(int k=0;k<=depth;k++) total+=area[row[k]];
        ++countAll;
        if(total<30000) ++under;
        else {
            fill(row.begin()+depth+1,row.end(),-1);
            cout.write(reinterpret_cast<const char*>(row.data()),sizeof(row));
        }
        if(depth<4) {
            vector<int> choices;
            if(depth) choices.assign(next.begin()+j+1,next.end());
            for(int k:edges[i]) if(!banned[k]) choices.push_back(k);
            sort(choices.begin(),choices.end());
            choices.erase(unique(choices.begin(),choices.end()),choices.end());
            visit(move(choices),depth+1);
        }
    }
    for(int i:next) --banned[i];
}
int main(){
    int n,m;
    cin>>n>>m;
    edges.resize(n);area.resize(n);banned.resize(n);
    vector<int> roots;
    for(int i=0;i<n;i++){
        int size;
        cin>>area[i]>>size;
        edges[i].resize(size);
        for(int &j:edges[i]) cin>>j;
        if(i<m)roots.push_back(i);
    }
    visit(move(roots),0);
    cerr<<countAll<<" "<<under<<" "<<countAll-under<<endl;
}
