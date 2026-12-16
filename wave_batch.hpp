// Host side of the waterwave batch: one line of input and one PPM per frame.
// Include after path.h, with ALAYA_WAVE_BATCH defined.
#pragma once
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <string>
struct WaveBatch {
  using Clock=chrono::steady_clock;
  int index=0;
  Clock::time_point started;
  // Read the next camera and wave. Returns false at the end of the input.
  bool next(Camera &c,WaveFrame &w){
    F aim,up;
    float lens;
    if(!(cin>>index)){
      if(!cin.eof())throw runtime_error("invalid batch input");
      return false;
    }
    if(index<0 || index>9999 ||
       !(cin>>c.eye.x>>c.eye.y>>c.eye.z>>aim.x>>aim.y>>aim.z
            >>up.x>>up.y>>up.z>>lens>>w.amp>>w.lip>>w.freq>>w.phase
            >>w.crest>>w.angle>>w.detail))throw runtime_error("invalid wave frame");
    c.front=norm(c.eye-aim);
    F horizontal=norm(cp(up,c.front));
    c.right=horizontal*lens;
    c.up=cp(c.front,horizontal)*lens;
    return true;
  }
  void start(){started=Clock::now();}
  // Write to a temporary name so that an interrupted run leaves no partial frame.
  void write(const vector<F> &rgb,const Camera &c){
    auto done=Clock::now();
    const char *folder=getenv("ALAYA_WAVE_OUT");
    if(!folder)throw runtime_error("ALAYA_WAVE_OUT missing");
    char leaf[32];
    snprintf(leaf,sizeof(leaf),"/frame-%04d.ppm",index);
    string name=string(folder)+leaf,tmp=name+".part";
    ofstream file(tmp,ios::binary);
    file<<"P6\n"<<c.w<<" "<<c.h<<"\n255\n";
    for(F pixel:rgb){
      for(float x:{pixel.x,pixel.y,pixel.z}){
        if(!isfinite(x))throw runtime_error("nonfinite pixel");
        x=x/c.spp*.85;
        x=x*(2.51f*x+.03f)/(x*(2.43f*x+.59f)+.14f);
        file.put((unsigned char)(255*pow(sat(x),1/2.2f)+.5f));
      }
    }
    file.close();
    if(!file || std::rename(tmp.c_str(),name.c_str()))throw runtime_error("frame write failed");
    cerr<<"frame "<<index+1<<" render+copy "<<chrono::duration<double>(done-started).count()
        <<" s, total "<<chrono::duration<double>(Clock::now()-started).count()<<" s\n";
  }
};
