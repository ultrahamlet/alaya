// Compact-support Wyvill fields. Coordinates are Z-up in graph space.
// A density is not a distance: bracket the first crossing using interval bounds.
#include <stdexcept>
#include <cstdint>
#include <chrono>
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
  float displacementMargin=0;
#ifdef ALAYA_CUDA_TREE
  bool deferred=false;
#endif
  BlobIds members(const BlobCell &cell) const {
    return {pool.data()+cell.offset,cell.count};
  }

  BlobField(Placement p,float level,vector<Ball> data,float margin=0):tr(p),iso(level),balls(std::move(data)),displacementMargin(margin){
    auto begin=std::chrono::steady_clock::now();
    F lo=balls.front().center,hi=lo;
    for(size_t n=balls.size();n>32768 && maxDepth<12;n/=4) ++maxDepth;
    for(int i=0;i<int(balls.size());i++){
      const Ball &b=balls[i];
      F a=b.center-b.bounds(),z=b.center+b.bounds();
      lo={min(lo.x,a.x),min(lo.y,a.y),min(lo.z,a.z)};
      hi={max(hi.x,z.x),max(hi.y,z.y),max(hi.z,z.z)};
    }
    F extent=hi-lo;
    cells.push_back({(hi+lo)*.5f,.50001f*max({extent.x,extent.y,extent.z})+margin});
#ifdef ALAYA_CUDA_TREE
    auto supported=[](float e){return e==2.f || e==4.f;};
    deferred=!getenv("ALAYA_HOST_TREE") &&
      all_of(balls.begin(),balls.end(),[&](const Ball &b){
        return supported(b.exponent.x) && supported(b.exponent.y) && supported(b.exponent.z);
      });
    if(deferred)return;
#endif
    const double rootSeconds=std::chrono::duration<double>(std::chrono::steady_clock::now()-begin).count();
    buildHost();
    buildSeconds+=rootSeconds;
  }

  void buildHost(){
    auto begin=std::chrono::steady_clock::now();
#ifdef ALAYA_CUDA_TREE
    deferred=false;
#endif
    vector<int> ids;
    ids.reserve(balls.size());
    for(size_t i=0;i<balls.size();++i) ids.push_back(int(i));
    split(0,0,std::move(ids));
    pool.shrink_to_fit();
    cells.shrink_to_fit();
    buildSeconds=std::chrono::duration<double>(std::chrono::steady_clock::now()-begin).count();
  }

  void split(int index,int depth,vector<int> ids){
    const F c=cells[index].center;
    const float h=cells[index].half*.5f;
    if(depth<maxDepth && ids.size()>8 && h>0){
      vector<int> children[8];
      F centers[8];
      size_t refs=0;
      for(int k=0;k<8;k++){
        F mid=centers[k]=c+F{k&1?h:-h,k&2?h:-h,k&4?h:-h};
        for(int id:ids){
          const auto &b=balls[id];
          F q=b.center-mid,r=b.bounds();
          if(fabsf(q.x)>h+r.x || fabsf(q.y)>h+r.y || fabsf(q.z)>h+r.z) continue;
          children[k].push_back(id);
        }
        refs+=children[k].size();
      }
      // Keep the parent if splitting would mostly duplicate its list.
      if(refs && refs<=4*ids.size()){
        int first=int(cells.size());
        cells[index].first=first;
        for(F mid:centers) cells.push_back({mid,h});
        vector<int>().swap(ids);
        for(int k=0;k<8;k++) split(first+k,depth+1,std::move(children[k]));
        return;
      }
    }
    cells[index].offset=pool.size();
    // Tighten supports only after partitioning so the bisection grid stays stable.
    for(int id:ids){
      const Ball &b=balls[id];
      F q=b.center-c,r=b.bounds();
      float half=cells[index].half;
      F u{max(0.f,fabsf(q.x)-half)/r.x,max(0.f,fabsf(q.y)-half)/r.y,
          max(0.f,fabsf(q.z)-half)/r.z};
      if(b.metric(u)<=1.00001f) pool.push_back(id);
    }
    cells[index].count=int(pool.size()-cells[index].offset);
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

  int leafIndex(F q) const {
    int leaf=0;
    while(cells[leaf].first>=0){
      F mid=cells[leaf].center;
      leaf=cells[leaf].first+(q.x>=mid.x)+2*(q.y>=mid.y)+4*(q.z>=mid.z);
    }
    return leaf;
  }

  F gradientLocal(F q) const {
    F g{};
    // Each leaf includes all supports touching it, including split planes.
    int leaf=leafIndex(q);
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
    return g;
  }

  // q is already local, unlike the world point taken by normal().
  float signedDistance(F q) const {
    int leaf=leafIndex(q);
    float value=density(q,members(cells[leaf]));
    F grad=gradientLocal(q);
    float magnitude=sqrtf(dp(grad,grad));
    return (iso-value)/max(magnitude,1e-8f);
  }

  F normal(F p) const {
    return norm(tr.rotate(gradientLocal(tr.local(p))));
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
    throw runtime_error("invalid blob-bulk size (1 to 16000000 complete records)");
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
