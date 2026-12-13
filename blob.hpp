// Compact-support Wyvill fields. Coordinates are Z-up in graph space.
// A density is not a distance: bracket the first crossing using interval bounds.
struct Ball {
  F center, radii, exponent;
  float weight;
  static float power(float a,float e) {
    if(e==2) return a*a;
    if(e==4) return a*a*a*a;
    return powf(fabsf(a),e);
  }
  float metric(F q) const {
    return power(q.x,exponent.x)+power(q.y,exponent.y)+power(q.z,exponent.z);
  }
  F unit(F p) const {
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
  vector<int> ids;
  int first=-1;
};

struct BlobField {
  Placement tr;
  float iso;
  vector<Ball> balls;
  vector<BlobCell> cells;

  BlobField(Placement p,float level,vector<Ball> data):tr(p),iso(level),balls(std::move(data)){
    F lo=balls.front().center,hi=lo;
    vector<int> ids;
    for(int i=0;i<int(balls.size());i++){
      const Ball &b=balls[i];
      F a=b.center-b.radii,z=b.center+b.radii;
      lo={min(lo.x,a.x),min(lo.y,a.y),min(lo.z,a.z)};
      hi={max(hi.x,z.x),max(hi.y,z.y),max(hi.z,z.z)};
      ids.push_back(i);
    }
    F extent=hi-lo;
    cells.push_back({(hi+lo)*.5f,.50001f*max({extent.x,extent.y,extent.z}),std::move(ids)});
    split(0,0);
  }

  void split(int index,int depth){
    if(depth>=6 || cells[index].ids.size()<=8) return;
    const F c=cells[index].center;
    const float h=cells[index].half*.5f;
    int start=int(cells.size());
    size_t refs=0;
    for(int k=0;k<8;k++){
      F mid=c+F{k&1?h:-h,k&2?h:-h,k&4?h:-h};
      BlobCell child{mid,h,{}};
      for(int id:cells[index].ids){
        auto &b=balls[id];
        F q=b.center-mid;
        if(fabsf(q.x)<=h+b.radii.x && fabsf(q.y)<=h+b.radii.y && fabsf(q.z)<=h+b.radii.z)
          child.ids.push_back(id);
      }
      refs+=child.ids.size();
      cells.push_back(std::move(child));
    }
    // Stop if the supports overlap so much that subdivision duplicates all work.
    if(refs>4*cells[index].ids.size()){
      cells.resize(start);
      return;
    }
    cells[index].first=start;
    cells[index].ids.clear();
    for(int k=0;k<8;k++) split(start+k,depth+1);
  }

  float density(F p,const vector<int>& ids) const {
    float sum=0;
    for(int i:ids) sum+=balls[i].value(p);
    return sum;
  }

  bool bracket(F o,F d,const vector<int>& ids,float a,float b,float &hit,int depth=0) const {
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
      float x=ball.weight*Ball::kernel(nearQ),y=ball.weight*Ball::kernel(farQ);
      lower+=min(x,y); upper+=max(x,y);
    }
    if(upper<iso || lower>iso) return false;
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
    if(cell.first<0 && cell.ids.empty()) return false;
    F q=o-cell.center;
    float a=.00009f,b=best;
    auto slab=[&](float p,float dir){
      if(fabsf(dir)<1e-20f) return fabsf(p)<=cell.half;
      float x=(-cell.half-p)/dir,y=(cell.half-p)/dir;
      a=max(a,min(x,y)); b=min(b,max(x,y));
      return a<b;
    };
    if(!slab(q.x,d.x)||!slab(q.y,d.y)||!slab(q.z,d.z)) return false;
    if(cell.first<0) return bracket(o,d,cell.ids,a,b,best);
    bool found=false;
    for(int k=0;k<8;k++) found|=trace(o,d,cell.first+k,best);
    return found;
  }

  F normal(F p) const {
    F q=tr.local(p),g{};
    for(const Ball &b:balls){
      F u=b.unit(q-b.center);
      float v=b.metric(u);
      if(v>=1) continue;
      auto deriv=[](float x,float e,float r){
        return e*copysignf(Ball::power(x,e-1),x)/r;
      };
      F grad{deriv(u.x,b.exponent.x,b.radii.x),deriv(u.y,b.exponent.y,b.radii.y),
             deriv(u.z,b.exponent.z,b.radii.z)};
      g=g+grad*(b.weight*(1-v)*(22-12*v)/9.f);
    }
    return norm(tr.rotate(g));
  }
};
