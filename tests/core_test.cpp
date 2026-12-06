#include "core.h"
#include <assert.h>
#include <string>
#include <random>
#include <iostream>

bool feed(monitor::Core& c,const char* body,uint32_t now=1000) {
  char line[256];snprintf(line,sizeof(line),"%s*%04X",body,unsigned(monitor::crc16(body,strlen(body))));
  return c.process(line,now);
}
int main() {
  using namespace monitor;
  assert(crc16("123456789",9)==0x29b1);
  Core c;
  assert(feed(c,"ACK,1"));assert(c.acknowledged);
  assert(feed(c,"M,1,1796559000,380,620,410,560,630,13000,32768,2000,300"));
  assert(c.live.cpu==380&&c.online(5999)&&!c.online(6000));
  assert(!feed(c,"M,2,1796559000,1001,620,410,560,630,13000,32768,2000,300"));
  assert(c.live.cpu==380);
  assert(!feed(c,"M,2,1796559000,0,0,0,0,0,90000,100,0,0"));
  c.expect(9,'S',1);
  assert(!feed(c,"B,8,S,2,420,890,1796500000,1796559000,1"));
  assert(!feed(c,"B,9,S,121,420,890,1796500000,1796559000,1"));
  assert(feed(c,"B,9,S,2,420,890,1796500000,1796559000,1"));
  assert(!feed(c,"P,9,2,100,200,300"));
  assert(feed(c,"P,9,0,100,-1,300"));
  assert(!feed(c,"E,9"));assert(!c.graph.valid);
  assert(feed(c,"P,9,0,100,-1,300"));assert(c.received==1);
  assert(feed(c,"P,9,1,200,500,400"));assert(feed(c,"E,9"));
  assert(c.graph.valid&&c.graph.points[0][1]==-1&&c.graph.mean==420);
  c.expect(10,'A',0);assert(!c.graph.valid);
  assert(!feed(c,"P,9,1,200,500,400"));
  char bad[]="ACK,1*0000";assert(!c.process(bad,100));
  assert(sliderDays(-100)==1&&sliderDays(42)==1&&sliderDays(265)==30&&sliderDays(999)==30);
  assert(tabAt(319,239)==2&&tabAt(10,199)==-1&&tabAt(320,210)==-1);
  // Every legal CRC is followed by hostile random token sequences; bounds must
  // hold even when transport integrity is valid but payload data is malformed.
  std::mt19937 rng(2432);
  for(int n=0;n<10000;++n){std::string body="P,";for(int j=0;j<int(rng()%150);++j)body+=char(32+rng()%95);feed(c,body.c_str());}
  Core rollover;assert(feed(rollover,"M,1,1796559000,0,0,0,-1,-1,0,1,-1,-1",0xffffff00));
  assert(rollover.online(100));assert(!rollover.online(6000));
  std::cout<<"PASS: CRC, live validation, timeout/wraparound, graph transactions, stale/incomplete frames, UI bounds, 10000 malformed frames.\n";
}
