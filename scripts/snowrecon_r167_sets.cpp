// Enumerate connected subsets by minimum corridor root. At each depth, a
// skipped neighbour stays excluded for all later siblings (unique traversal).
#include <array>
#include <iostream>
#include <sstream>
#include <vector>
#include <algorithm>
#include <cstdint>
using namespace std;
vector<vector<int>> graph;
vector<int> used, seed;
array<int,5> group;
array<uint64_t,5> totals{};
void walk(int depth, vector<int> stack){
    int last=group[depth-1];
    ++totals[depth-1];
    array<uint16_t,5> key{};
    for(int i=0;i<depth;i++)key[i]=group[i]+1;
    sort(key.begin(),key.begin()+depth);
    if(fwrite(key.data(),sizeof(uint16_t),5,stdout)!=5)abort();
    if(depth==5)return;
    vector<int> added;
    for(int v:graph[last])if(!used[v]){
        used[v]=1;
        added.push_back(v);
        stack.push_back(v);
    }
    while(!stack.empty()){
        group[depth]=stack.back();
        stack.pop_back();
        walk(depth+1,stack);
    }
    for(int v:added)used[v]=0;
}
int main(){
    string line;
    while(getline(cin,line)){
        istringstream s(line);
        int x;
        s>>x;
        seed.push_back(x);
        graph.emplace_back();
        while(s>>x)graph.back().push_back(x);
    }
    if (graph.size()>65535)return 1;
    used.resize(seed.size());
    for(int i=0;i<int(seed.size());++i)if(seed[i]){
        used[i]=1;
        group[0]=i;
        walk(1,{});
    }
    for(auto x:totals)cerr<<x<<" ";
    cerr<<endl;
}
