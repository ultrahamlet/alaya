// Compact-support Wyvill fields. Coordinates are Z-up in graph space.
// A density is not a distance: bracket the first crossing using interval bounds.
#include <stdexcept>
#include <cstdint>
#include <chrono>
#include <thread>
#include <atomic>
struct Ball {
  F center, radii, exponent;
  float weight;
  F axisX{1,0,0},axisY{0,1,0},axisZ{0,0,1};
  bool rotated=false;
  F bounds() const {
    if(!rotated) return radii;
    float r=max(radii.x,max(radii.y,radii.z));
    return {r,r,r};
  }
  static float power(float a,float e) {
    if(e==2) return a*a;
    if(e==4) return a*a*a*a;
    return powf(fabsf(a),e);
  }
  float metric(F q) const {
    return power(q.x,exponent.x)+power(q.y,exponent.y)+power(q.z,exponent.z);
  }
  F unit(F p) const {
    if(rotated) p={dp(axisX,p),dp(axisY,p),dp(axisZ,p)};
    return {p.x/radii.x,p.y/radii.y,p.z/radii.z};
  }
  static float kernel(float q) {
    float h=max(0.f,1.f-q);
    return h*h*(1.f-4.f/9.f*q);
  }
  float value(F p) const {return weight*kernel(metric(unit(p-center)));}
};

struct BlobCell {
  F center;
  float half;
  int first=-1;
  size_t offset=0;
  int count=0;
};

struct BlobIds {
  const int *ptr;
  int n;
  const int *begin() const {return ptr;}
  const int *end() const {return ptr+n;}
};

struct BlobField {
  Placement tr;
  float iso;
  vector<Ball> balls;
  vector<BlobCell> cells;
  vector<int> pool;
  int maxDepth=6;
  double buildSeconds=0;
  BlobIds members(const BlobCell &cell) const {
    return {pool.data()+cell.offset,cell.count};
  }

  BlobField(Placement p,float level,vector<Ball> data):tr(p),iso(level),balls(std::move(data)){
    auto begin=std::chrono::steady_clock::now();
    F lo=balls.front().center,hi=lo;
    vector<int> ids;
    ids.reserve(balls.size());
    for(size_t n=balls.size();n>32768 && maxDepth<12;n/=4) ++maxDepth;
    for(int i=0;i<int(balls.size());i++){
      const Ball &b=balls[i];
      F a=b.center-b.bounds(),z=b.center+b.bounds();
      lo={min(lo.x,a.x),min(lo.y,a.y),min(lo.z,a.z)};
      hi={max(hi.x,z.x),max(hi.y,z.y),max(hi.z,z.z)};
      ids.push_back(i);
    }
    F extent=hi-lo;
    cells.push_back({(hi+lo)*.5f,.50001f*max({extent.x,extent.y,extent.z})});
    // Large fields hand their depth-3 subtrees to workers; small ones stay serial.
    taskDepth=balls.size()>=1000000?3:-1;
    split(cells,pool,0,0,std::move(ids),taskDepth>=0);
    runJobs();
    pool.shrink_to_fit();
    cells.shrink_to_fit();
    buildSeconds=std::chrono::duration<double>(std::chrono::steady_clock::now()-begin).count();
  }

  // A deferred subtree: one node's eight children and everything below them.
  // Jobs are created by the serial pass in depth-first order and appended in
  // that same order, so the finished layout never depends on the thread count.
  struct Chunk {
    int parent; float half; int depth;
    F centers[8];
    vector<int> kids[8];
    vector<BlobCell> cells;
    vector<int> pool;
  };
  vector<Chunk> jobs;
  int taskDepth=-1;

  void split(vector<BlobCell> &C,vector<int> &P,int index,int depth,vector<int> ids,bool defer){
    const F c=C[index].center;
    const float h=C[index].half*.5f;
    if(depth<maxDepth && ids.size()>8 && h>0){
      vector<int> children[8];
      F centers[8];
      size_t refs=0;
      for(int k=0;k<8;k++) centers[k]=c+F{k&1?h:-h,k&2?h:-h,k&4?h:-h};
      auto classify=[&](int k){
        const F mid=centers[k];
        for(int id:ids){
          const auto &b=balls[id];
          F q=b.center-mid,r=b.bounds();
          if(fabsf(q.x)>h+r.x || fabsf(q.y)>h+r.y || fabsf(q.z)>h+r.z) continue;
          children[k].push_back(id);
        }
      };
      // The shallow nodes are few and hold huge lists, so split them by child.
      // Each child owns its vector, so the ids stay ascending either way.
      if(defer && ids.size()>=(size_t(1)<<16)){
        vector<std::thread> part;
        for(int k=0;k<8;k++) part.emplace_back(classify,k);
        for(auto &t:part) t.join();
      } else {
        for(int k=0;k<8;k++) classify(k);
      }
      for(int k=0;k<8;k++) refs+=children[k].size();
      // Keep the parent if splitting would mostly duplicate its list.
      if(refs && refs<=4*ids.size()){
        vector<int>().swap(ids);
        if(defer && depth==taskDepth){
          jobs.push_back(Chunk{index,h,depth});
          Chunk &j=jobs.back();
          for(int k=0;k<8;k++){ j.centers[k]=centers[k]; j.kids[k]=std::move(children[k]); }
          return;
        }
        int first=int(C.size());
        C[index].first=first;
        for(F mid:centers) C.push_back({mid,h});
        for(int k=0;k<8;k++) split(C,P,first+k,depth+1,std::move(children[k]),defer);
        return;
      }
    }
    C[index].offset=P.size();
    // Tighten supports only after partitioning so the bisection grid stays stable.
    for(int id:ids){
      const Ball &b=balls[id];
      F q=b.center-c,r=b.bounds();
      float half=C[index].half;
      F u{max(0.f,fabsf(q.x)-half)/r.x,max(0.f,fabsf(q.y)-half)/r.y,
          max(0.f,fabsf(q.z)-half)/r.z};
      if(b.metric(u)<=1.00001f) P.push_back(id);
    }
    C[index].count=int(P.size()-C[index].offset);
  }

  // Build the deferred subtrees on worker threads, then append them in job order.
  void runJobs(){
    if(jobs.empty()) return;
    std::atomic<size_t> next{0};
    auto worker=[&]{
      for(;;){
        size_t i=next++;
        if(i>=jobs.size()) return;
        Chunk &j=jobs[i];
        j.cells.reserve(8);
        for(int k=0;k<8;k++) j.cells.push_back({j.centers[k],j.half});
        for(int k=0;k<8;k++) split(j.cells,j.pool,k,j.depth+1,std::move(j.kids[k]),false);
        for(int k=0;k<8;k++) vector<int>().swap(j.kids[k]);
      }
    };
    unsigned n=std::thread::hardware_concurrency();
    if(n<1u) n=1u;
    if(n>32u) n=32u;
    if(n>jobs.size()) n=unsigned(jobs.size());
    vector<std::thread> workers;
    for(unsigned i=0;i<n;i++) workers.emplace_back(worker);
    for(auto &w:workers) w.join();
    for(Chunk &j:jobs){
      int base=int(cells.size());
      size_t pbase=pool.size();
      cells[j.parent].first=base;
      for(BlobCell cell:j.cells){
        if(cell.first>=0) cell.first+=base;
        cell.offset+=pbase;
        cells.push_back(cell);
      }
      pool.insert(pool.end(),j.pool.begin(),j.pool.end());
      vector<BlobCell>().swap(j.cells);
      vector<int>().swap(j.pool);
    }
    vector<Chunk>().swap(jobs);
  }

  float density(F p,BlobIds ids) const {
    float sum=0;
    for(int i:ids) sum+=balls[i].value(p);
    return sum;
  }

  bool bracket(F o,F d,const vector<int>& ids,float a,float b,float &hit) const {
    return bracket(o,d,BlobIds{ids.data(),int(ids.size())},a,b,hit,0);
  }

  bool bracket(F o,F d,BlobIds ids,float a,float b,float &hit,int depth) const {
    int active[48],count=0;
    F start=o+d*a,stop=o+d*b;
    float lower=0,upper=0;
    for(int i:ids){
      const Ball &ball=balls[i];
      F u=ball.unit(start-ball.center),v=ball.unit(stop-ball.center);
      float nearQ,farQ=max(ball.metric(u),ball.metric(v));
      if(ball.exponent.x==2 && ball.exponent.y==2 && ball.exponent.z==2){
        F dv=v-u;
        F closest=u+dv*sat(-dp(u,dv)/max(1e-30f,dp(dv,dv)));
        nearQ=dp(closest,closest);
      } else {
        // Convex powers: extrema at endpoints for max, componentwise bound for min.
        auto gap=[](float x,float y){return max(0.f,max(min(x,y),-max(x,y)));};
        nearQ=ball.metric({gap(u.x,v.x),gap(u.y,v.y),gap(u.z,v.z)});
      }
      if(nearQ>1.00001f) continue;
      if(count<48) active[count]=i;
      ++count;
      float x=ball.weight*Ball::kernel(nearQ),y=ball.weight*Ball::kernel(farQ);
      lower+=min(x,y); upper+=max(x,y);
    }
    if(upper<iso || lower>iso) return false;
    // Overflow retains the full list, never truncates overlapping supports.
    if(count>0 && count<=48 && count<ids.n) ids={active,count};
    float m=(a+b)*.5f;
    if(b-a<.000025f || depth==32 || m==a || m==b){
      float x=density(start,ids)-iso,y=density(stop,ids)-iso;
      if((x<0)==(y<0) && x!=0 && y!=0) return false;
      hit=m;
      return true;
    }
    return bracket(o,d,ids,a,m,hit,depth+1) || bracket(o,d,ids,m,b,hit,depth+1);
  }

  bool trace(F o,F d,int index,float &best) const {
    const auto &cell=cells[index];
    if(cell.first<0 && cell.count==0) return false;
    F q=o-cell.center;
    float a=.00009f,b=best;
    auto slab=[&](float p,float dir){
      if(fabsf(dir)<1e-20f) return fabsf(p)<=cell.half;
      float x=(-cell.half-p)/dir,y=(cell.half-p)/dir;
      a=max(a,min(x,y)); b=min(b,max(x,y));
      return a<b;
    };
    if(!slab(q.x,d.x)||!slab(q.y,d.y)||!slab(q.z,d.z)) return false;
    if(cell.first<0) return bracket(o,d,members(cell),a,b,best,0);
    // Along the ray each axis crosses its split plane at most once.
    // XOR orders the intersected octants monotonically, including negative rays.
    int mask=(d.x<0)+2*(d.y<0)+4*(d.z<0);
    for(int k=0;k<8;k++)
      if(trace(o,d,cell.first+(k^mask),best)) return true;
    return false;
  }

  F normal(F p) const {
    F q=tr.local(p),g{};
    // Each leaf includes all supports touching it, including split planes.
    int leaf=0;
    while(cells[leaf].first>=0){
      F mid=cells[leaf].center;
      leaf=cells[leaf].first+(q.x>=mid.x)+2*(q.y>=mid.y)+4*(q.z>=mid.z);
    }
    for(int id:members(cells[leaf])){
      const Ball &b=balls[id];
      F u=b.unit(q-b.center);
      float v=b.metric(u);
      if(v>=1) continue;
      auto deriv=[](float x,float e,float r){
        return e*copysignf(Ball::power(x,e-1),x)/r;
      };
      F grad{deriv(u.x,b.exponent.x,b.radii.x),deriv(u.y,b.exponent.y,b.radii.y),
             deriv(u.z,b.exponent.z,b.radii.z)};
      if(b.rotated) grad=b.axisX*grad.x+b.axisY*grad.y+b.axisZ*grad.z;
      g=g+grad*(b.weight*(1-v)*(22-12*v)/9.f);
    }
    return norm(tr.rotate(g));
  }
};

// SQM packed little-endian float32. Keep binary data out of generated code.
inline vector<Ball> readBulk(const char* file,int width,float weight){
  static_assert(sizeof(float)==4,"requires float32");
  uint16_t endian=1;
  if(*reinterpret_cast<unsigned char*>(&endian)!=1) throw runtime_error("requires little endian");
  ifstream input(file,ios::binary|ios::ate);
  if(!input) throw runtime_error(string("cannot open blob-bulk: ")+file);
  streamoff size=input.tellg(), stride=width*4;
  if(size<=0 || size%stride || size/stride>200000000)
    throw runtime_error("invalid blob-bulk size (1 to 200000000 complete records)");
  input.seekg(0);
  vector<Ball> data;
  data.reserve(size/stride);
  for(long long i=0,records=size/stride;i<records;++i){
    float f[9];
    if(!input.read(reinterpret_cast<char*>(f),stride)) throw runtime_error("short blob-bulk read");
    for(int j=0;j<width;++j)
      if(!isfinite(f[j])) throw runtime_error("nonfinite blob-bulk record "+to_string(i));
    F r=width==9?F{f[3],f[4],f[5]}:F{f[3],f[3],f[3]};
    if(min(r.x,min(r.y,r.z))<=0) throw runtime_error("invalid blob-bulk scale "+to_string(i));
    Ball b{{f[0],f[1],f[2]},r,{2,2,2},width==5?f[4]:weight};
    if(width==9 && (f[6] || f[7] || f[8])){
      // Local axes after XYZ rotations in degrees (Rz Ry Rx).
      constexpr float rad=0.017453292519943295f;
      float x=f[6]*rad,y=f[7]*rad,z=f[8]*rad;
      float cx=cosf(x),cy=cosf(y),cz=cosf(z),sx=sinf(x),sy=sinf(y),sz=sinf(z);
      b.axisX={cz*cy,sz*cy,-sy};
      b.axisY={cz*sy*sx-sz*cx,sz*sy*sx+cz*cx,cy*sx};
      b.axisZ={cz*sy*cx+sz*sx,sz*sy*cx-cz*sx,cy*cx};
      b.rotated=true;
    }
    data.push_back(b);
  }
  return data;
}
