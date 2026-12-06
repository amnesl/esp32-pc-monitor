#pragma once
#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <limits.h>

namespace monitor {
constexpr int MAX_POINTS=120;
constexpr size_t MAX_FRAME=240;

inline uint16_t crc16(const char* data, size_t length) {
  uint16_t crc=0xffff;
  for(size_t i=0;i<length;++i) {
    crc^=uint16_t(uint8_t(data[i]))<<8;
    for(int j=0;j<8;++j) crc=(crc&0x8000)?uint16_t((crc<<1)^0x1021):uint16_t(crc<<1);
  }
  return crc;
}
inline bool integer(const char* s, int32_t lo, int32_t hi, int32_t& v) {
  if(!s || !*s) return false;
  char* end=nullptr;
  long long x=strtoll(s,&end,10);
  if(*end || x<lo || x>hi) return false;
  v=int32_t(x); return true;
}
inline int clamp(int x,int a,int b) { return x<a?a:(x>b?b:x); }
inline int sliderDays(int x) { return 1+(clamp(x,42,265)-42)*29/223; }
inline int tabAt(int x,int y) { return y>=200 && y<240 && x>=0 && x<320 ? clamp(x/107,0,2) : -1; }

struct Live {
  int32_t cpu=-1,gpu=-1,ram=-1,cpuTemp=-1,gpuTemp=-1;
  int32_t ramUsed=0,ramTotal=0,rx=-1,tx=-1;
  uint32_t timestamp=0,received=0;
  bool valid=false;
};
struct Graph {
  int16_t points[MAX_POINTS][3];
  int32_t mean=-1,peak=-1;
  uint32_t start=0,end=0;
  uint16_t count=0;
  uint8_t metric=0;
  char kind='A';
  bool valid=false;
};
struct Core {
  Live live;
  Graph graph,staging;
  bool seen[MAX_POINTS]{};
  int32_t expected=0,transaction=0;
  uint16_t received=0;
  char expectedKind='A';
  uint8_t expectedMetric=0;
  bool acknowledged=false,changed=true;

  void expect(int32_t request,char kind,int metric,bool clear=true) {
    expected=request;expectedKind=kind;expectedMetric=uint8_t(metric);
    transaction=0;if(clear)graph.valid=false;changed=true;
  }
  bool online(uint32_t now) const { return live.valid && uint32_t(now-live.received)<5000; }
  bool process(char* frame,uint32_t now) {
    const size_t n=strlen(frame);
    if(n<6 || n>=MAX_FRAME) return false;
    char* star=strrchr(frame,'*');
    if(!star || strlen(star+1)!=4) return false;
    for(char* p=star+1;*p;++p) if(!((*p>='0'&&*p<='9')||(*p>='A'&&*p<='F')||(*p>='a'&&*p<='f'))) return false;
    if(crc16(frame,size_t(star-frame))!=strtoul(star+1,nullptr,16)) return false;
    *star=0;
    char* fields[16];int count=0;char* cursor=frame;
    while(cursor && count<16) {
      fields[count++]=cursor;char* comma=strchr(cursor,',');
      if(comma) {*comma=0;cursor=comma+1;}else cursor=nullptr;
    }
    if(cursor || count<2) return false;
    auto read=[&](int i,int32_t lo,int32_t hi,int32_t& value){return i<count && integer(fields[i],lo,hi,value);};
    if(!strcmp(fields[0],"ACK") && count==2 && !strcmp(fields[1],"1")) {acknowledged=true;return true;}
    int32_t id;
    if(!read(1,0,INT32_MAX,id)) return false;
    if(!strcmp(fields[0],"M") && count==12) {
      Live v;int32_t stamp;
      if(!read(2,0,INT32_MAX,stamp) || !read(3,-1,1000,v.cpu) || !read(4,-1,1000,v.gpu) || !read(5,-1,1000,v.ram) ||
         !read(6,-1,1500,v.cpuTemp) || !read(7,-1,1500,v.gpuTemp) || !read(8,0,INT32_MAX,v.ramUsed) ||
         !read(9,0,INT32_MAX,v.ramTotal) || !read(10,-1,INT32_MAX,v.rx) || !read(11,-1,INT32_MAX,v.tx)) return false;
      if(v.ramUsed>v.ramTotal) return false;
      v.timestamp=uint32_t(stamp);v.received=now;v.valid=true;live=v;changed=true;return true;
    }
    if(id!=expected || id<=0) return false;
    if(!strcmp(fields[0],"B") && count==9) {
      int32_t len,mean,peak,start,end,metric;
      if(strlen(fields[2])!=1 || fields[2][0]!=expectedKind || !read(3,1,MAX_POINTS,len) ||
         !read(4,-1,1000,mean) || !read(5,-1,1000,peak) || !read(6,0,INT32_MAX,start) ||
         !read(7,0,INT32_MAX,end) || !read(8,0,2,metric) || metric!=expectedMetric || end<start) return false;
      staging=Graph{};staging.count=uint16_t(len);staging.kind=fields[2][0];staging.mean=mean;staging.peak=peak;
      staging.start=uint32_t(start);staging.end=uint32_t(end);staging.metric=uint8_t(metric);
      memset(seen,0,sizeof(seen));received=0;transaction=id;return true;
    }
    if(id!=transaction) return false;
    if(!strcmp(fields[0],"P") && count==6) {
      int32_t i,a,b,c;
      if(!read(2,0,staging.count-1,i) || !read(3,-1,1000,a) || !read(4,-1,1000,b) || !read(5,-1,1000,c))return false;
      if(!seen[i]) {seen[i]=true;++received;}
      staging.points[i][0]=int16_t(a);staging.points[i][1]=int16_t(b);staging.points[i][2]=int16_t(c);return true;
    }
    if(!strcmp(fields[0],"E") && count==2 && received==staging.count) {
      staging.valid=true;graph=staging;transaction=0;changed=true;return true;
    }
    return false;
  }
};
} // namespace monitor
