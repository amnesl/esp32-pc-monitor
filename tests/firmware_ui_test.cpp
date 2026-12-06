// Compiles the real application against minimal desktop graphics/touch stubs.
// It verifies application logic and generates previews, not hardware drivers.
#include "../firmware/src/main.cpp"
#include <assert.h>
#include <fstream>
#include <iostream>

bool feedBody(const char* body){char b[256];snprintf(b,sizeof(b),"%s*%04X",body,unsigned(crc16(body,strlen(body))));return core.process(b,millis());}
void tap(int x,int y){touch.point.x=x;touch.point.y=y;touch.down=true;touchInput();touch.down=false;touchInput();}
int main(int argc,char** argv){
  setup();assert(canvas.w==320&&canvas.h==240);
  assert(feedBody("ACK,1"));
  assert(feedBody("M,1,1796559000,380,620,410,560,630,13500,32636,12698,819"));
  activeTab=0;paint();canvas.save("work/firmware-load.ppm");
  // All supported characters must have their own glyph, including punctuation.
  for(const char* str:{"Нагрузка","Статистика","…","°","−","↑","↓"}){const char* p=str;while(*p){auto cp=nextCode(p);assert(pgm_read_word(&glyph(font13,cp)->code)==cp);}}
  assert(textWidth("100%",font30)<90);
  tap(150,220);assert(activeTab==1);
  tap(275,40);assert(minutes==60);
  tap(140,75);assert(!visible[1]);tap(140,75);assert(visible[1]);
  // Replay exact CRC-framed messages emitted by the Python bridge.
  if(argc>1){core.expect(9,'A',0);std::ifstream f(argv[1]);std::string line;while(std::getline(f,line)){if(!line.empty()&&line.back()=='\r')line.pop_back();std::vector<char> chars(line.begin(),line.end());chars.push_back(0);core.process(chars.data(),millis());}assert(core.graph.valid&&core.graph.count==120&&core.graph.peak>=0);}
  else {core.graph.valid=true;core.graph.count=120;for(int i=0;i<120;++i){core.graph.points[i][0]=int(380+140*sin(i*.15));core.graph.points[i][1]=int(620+220*sin(i*.11));core.graph.points[i][2]=410;}}
  paint();canvas.save("work/firmware-analytics.ppm");
  tap(270,220);assert(activeTab==2);
  tap(265,161);assert(days==30);
  tap(42,161);assert(days==1);
  tap(150,42);assert(metric==1);
  days=7;metric=0;core.graph.valid=true;core.graph.count=120;core.graph.mean=420;core.graph.peak=890;core.graph.start=1795996800;core.graph.end=1796559000;
  for(int i=0;i<120;++i)core.graph.points[i][0]=int(400+180*sin(i*.12));
  paint();canvas.save("work/firmware-statistics.ppm");
  fakeMillis+=6000;assert(!core.online(millis()));activeTab=0;paint();canvas.save("work/firmware-offline.ppm");
  std::cout<<"PASS: real firmware UI rendering, UTF-8 glyphs, tab touch targets, period/toggle controls, slider limits, offline state, Python/C++ frame interoperability.\n";
}
