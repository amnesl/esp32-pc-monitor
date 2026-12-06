#include <Arduino.h>
#include <SPI.h>
#include <TFT_eSPI.h>
#include <XPT2046_Touchscreen.h>
#include <Preferences.h>
#include <time.h>
#include <math.h>
#include <initializer_list>
#include "core.h"
#include "ui_fonts.h"

using namespace monitor;
TFT_eSPI tft;
TFT_eSprite canvas(&tft);
SPIClass touchSPI(VSPI);
XPT2046_Touchscreen touch(33,36);
Preferences prefs;
Core core;
constexpr uint16_t BG=0x0883,CARD=0x1906,WHITE=0xf7bf,MUTED=0x94d7,GRID=0x29c9;
constexpr uint16_t COLORS[3]={0x563f,0x6ef3,0xfd8a};
int activeTab=0,minutes=15,days=7,metric=0;
bool visible[3]={true,true,true};
int32_t requestId=0;
uint32_t lastRequest=0,lastPaint=0,lastHello=0;
bool wasOnline=false,wasTouch=false,sliderDrag=false;
char rxBuffer[MAX_FRAME];size_t rxSize=0;bool rxOverflow=false;
struct Calibration {float ax,bx,cx,ay,by,cy;} calibration;

uint16_t nextCode(const char*& p) {
  uint8_t c=uint8_t(*p++);
  if(c<128) return c;
  if((c&0xe0)==0xc0 && *p) {uint16_t r=(c&31)<<6;r|=(uint8_t(*p++)&63);return r;}
  if((c&0xf0)==0xe0 && p[0] && p[1]) {uint16_t r=(c&15)<<12;r|=(uint8_t(*p++)&63)<<6;r|=uint8_t(*p++)&63;return r;}
  return '?';
}
const UiGlyph* glyph(const UiFont& font,uint16_t code) {
  for(int i=0;i<font.count;++i) if(pgm_read_word(&font.glyphs[i].code)==code) return &font.glyphs[i];
  return &font.glyphs['?'-32];
}
int textWidth(const char* text,const UiFont& f) {
  int w=0;while(*text) w+=pgm_read_byte(&glyph(f,nextCode(text))->advance);return w;
}
void text(int x,int y,const char* value,const UiFont& f=font13,uint16_t color=WHITE) {
  const char* p=value;
  while(*p) {
    const UiGlyph* g=glyph(f,nextCode(p));
    const int w=pgm_read_byte(&g->width),advance=pgm_read_byte(&g->advance);
    const uint16_t offset=pgm_read_word(&g->offset);
    const int stride=(w+7)/8;
    for(int row=0;row<f.height;++row) {
      int run=-1;
      for(int col=0;col<=w;++col) {
        bool on=col<w && (pgm_read_byte(f.bits+offset+row*stride+col/8)&(128>>(col%8)));
        if(on && run<0) run=col;
        if(!on && run>=0) {canvas.drawFastHLine(x+run,y+row,col-run,color);run=-1;}
      }
    }
    x+=advance;
  }
}
void rightText(int right,int y,const char* value,const UiFont& f,uint16_t color=WHITE) {text(right-textWidth(value,f),y,value,f,color);}
void center(int x,int y,int w,const char* value,const UiFont& f,uint16_t color=WHITE) {text(x+(w-textWidth(value,f))/2,y,value,f,color);}
void card(int x,int y,int w,int h,uint16_t color=CARD) {canvas.fillRoundRect(x,y,w,h,5,color);}
void pct(char* out,size_t n,int32_t value) {if(value<0)snprintf(out,n,"—");else snprintf(out,n,"%ld%%",long((value+5)/10));}
void temp(char* out,size_t n,int32_t value) {if(value<0)snprintf(out,n,"—");else snprintf(out,n,"%ld°C",long((value+5)/10));}
void rate(char* out,size_t n,int32_t value,const char* arrow) {
  if(value<0)snprintf(out,n,"%s —",arrow);
  else if(value>=1024)snprintf(out,n,"%s %.1f МБ/с",arrow,value/1024.0);
  else snprintf(out,n,"%s %ld КБ/с",arrow,long(value));
  for(char* p=out;*p;++p)if(*p=='.')*p=',';
}
void sendBody(const char* body) {Serial.printf("%s*%04X\n",body,unsigned(crc16(body,strlen(body))));}
void requestGraph(bool clear=true) {
  if(!core.acknowledged || activeTab==0) return;
  requestId=requestId>=INT32_MAX-1?1:requestId+1;
  char kind=activeTab==1?'A':'S';
  core.expect(requestId,kind,activeTab==1?0:metric,clear);
  char body[80];snprintf(body,sizeof(body),"Q,1,%c,%d,%d,%ld",kind,activeTab==1?minutes:days,activeTab==1?0:metric,long(requestId));
  sendBody(body);lastRequest=millis();
}
void header() {
  char title[60];
  if(activeTab==0)snprintf(title,sizeof(title),"МОНИТОР ПК");
  else if(activeTab==1)snprintf(title,sizeof(title),"ЗАГРУЗКА / ВРЕМЯ");
  else snprintf(title,sizeof(title),"ПОСЛЕДНИЕ %d ДН.",days);
  text(8,5,title,font10,MUTED);
  bool online=core.online(millis());canvas.fillCircle(265,12,3,online?COLORS[1]:MUTED);
  text(274,5,online?"USB":"НЕТ",font10,MUTED);
}
void tabs() {
  const char* names[]={"Нагрузка","Аналитика","Статистика"};
  for(int i=0;i<3;++i) {
    int x=i*107,w=i==2?106:107;
    canvas.fillRect(x,200,w,40,activeTab==i?CARD:BG);
    if(activeTab==i)canvas.fillRect(x+8,200,w-16,2,COLORS[0]);
    center(x,213,w,names[i],font13,activeTab==i?WHITE:MUTED);
  }
}
void loadView() {
  Live v=core.live;
  if(!core.online(millis())) {v=Live{};}
  char buf[64];
  for(int i=0;i<2;++i) {
    int x=i?164:8;int32_t value=i?v.gpu:v.cpu;
    card(x,27,148,73);text(x+9,33,i?"Видеокарта":"Процессор",font13,MUTED);
    pct(buf,sizeof(buf),value);text(x+8,51,buf,font30,COLORS[i]);
    temp(buf,sizeof(buf),i?v.gpuTemp:v.cpuTemp);rightText(x+139,66,buf,font15);
    canvas.fillRect(x+9,91,130,3,GRID);
    if(value>=0)canvas.fillRect(x+9,91,130*value/1000,3,COLORS[i]);
  }
  card(8,106,304,42);text(17,111,"ОПЕРАТИВНАЯ ПАМЯТЬ",font10,MUTED);
  pct(buf,sizeof(buf),v.ram);text(17,124,buf,font22,COLORS[2]);
  if(v.valid)snprintf(buf,sizeof(buf),"%.1f / %.1f ГБ",v.ramUsed/1024.0,v.ramTotal/1024.0);else snprintf(buf,sizeof(buf),"— / — ГБ");
  for(char* p=buf;*p;++p)if(*p=='.')*p=',';
  rightText(303,123,buf,font17);
  card(8,154,304,40);text(17,157,"ПРИЁМ",font10,MUTED);text(172,157,"ПЕРЕДАЧА",font10,MUTED);
  rate(buf,sizeof(buf),v.rx,"↓");text(17,171,buf,textWidth(buf,font17)>146?font13:font17);
  rate(buf,sizeof(buf),v.tx,"↑");text(172,171,buf,textWidth(buf,font17)>132?font13:font17);
}
void axes(int x,int y,int w,int h) {
  for(int percent=0;percent<=100;percent+=50) {
    int yy=y+h-percent*h/100;canvas.drawFastHLine(x,yy,w,GRID);
    char b[8];snprintf(b,sizeof(b),"%d",percent);text(7,yy-5,b,font10,MUTED);
  }
}
void graph(int x,int y,int w,int h) {
  axes(x,y,w,h);
  if(!core.graph.valid) {center(x,y+h/2-5,w,core.online(millis())?"Загрузка…":"Ожидание ПК",font12,MUTED);return;}
  bool any=false;
  for(int m=0;m<3;++m) {
    if(activeTab==1?!visible[m]:m!=metric)continue;
    int px=-1,py=-1;
    for(int i=0;i<core.graph.count;++i) {
      int v=core.graph.points[i][m];
      if(v<0) {px=-1;continue;}
      any=true;int xx=x+i*w/(core.graph.count>1?core.graph.count-1:1),yy=y+h-v*h/1000;
      if(px>=0)canvas.drawLine(px,py,xx,yy,COLORS[m]);
      canvas.fillCircle(xx,yy,1,COLORS[m]);px=xx;py=yy;
    }
  }
  if(!any)center(x,y+h/2-5,w,"Нет данных",font12,MUTED);
}
void metricButtons(int y,bool single) {
  const char* names[]={"CPU","GPU","RAM"};
  for(int i=0;i<3;++i) {
    int x=8+i*104;card(x,y,96,31,single&&metric==i?COLORS[i]:CARD);
    center(x,y+8,96,names[i],font12,single?(metric==i?BG:MUTED):(visible[i]?COLORS[i]:MUTED));
    if(!single && visible[i])canvas.fillCircle(x+12,y+15,3,COLORS[i]);
  }
}
void analyticsView() {
  const int options[]={5,15,30,60};
  for(int i=0;i<4;++i) {int x=8+i*78;card(x,26,70,31,minutes==options[i]?COLORS[0]:CARD);char b[20];snprintf(b,sizeof(b),"%d мин",options[i]);center(x,34,70,b,font12,minutes==options[i]?BG:MUTED);}
  metricButtons(63,false);graph(31,105,273,66);
  char b[20];snprintf(b,sizeof(b),"−%d",minutes);text(29,179,b,font10,MUTED);
  if(minutes%2)snprintf(b,sizeof(b),"−%.1f",minutes/2.0);else snprintf(b,sizeof(b),"−%d",minutes/2);
  for(char* p=b;*p;++p) {if(*p=='.')*p=',';}
  text(149,179,b,font10,MUTED);
  rightText(304,179,"0 мин",font10,MUTED);
}
void dateLabel(char* b,size_t n,uint32_t stamp,bool withTime) {
  time_t local=time_t(stamp)+10800;struct tm dt;
#ifdef _WIN32
  gmtime_s(&dt,&local);
#else
  gmtime_r(&local,&dt);
#endif
  strftime(b,n,withTime?"%H:%M":"%d.%m",&dt);
}
void statisticsView() {
  metricButtons(27,true);graph(31,72,273,55);
  if(core.graph.valid) {char b[24];dateLabel(b,sizeof(b),core.graph.end,days==1);text(31,134,b,font10,MUTED);dateLabel(b,sizeof(b),core.graph.start,days==1);rightText(304,134,b,font10,MUTED);}
  text(8,154,"1 д.",font10,MUTED);rightText(312,154,"30 д.",font10,MUTED);
  canvas.fillRoundRect(42,159,223,4,2,GRID);int sx=42+(days-1)*223/29;
  canvas.fillRoundRect(42,159,sx-42+1,4,2,COLORS[metric]);canvas.fillCircle(sx,161,7,COLORS[metric]);
  char a[24],b[64];pct(a,sizeof(a),core.graph.valid?core.graph.mean:-1);snprintf(b,sizeof(b),"Средняя %s",a);text(10,179,b,font13);
  pct(a,sizeof(a),core.graph.valid?core.graph.peak:-1);snprintf(b,sizeof(b),"Максимум %s",a);rightText(310,179,b,font13);
}
void paint() {canvas.fillSprite(BG);header();if(activeTab==0)loadView();else if(activeTab==1)analyticsView();else statisticsView();tabs();canvas.pushSprite(0,0);core.changed=false;lastPaint=millis();}

void calibrationScreen(int step) {
  canvas.fillSprite(BG);text(12,65,"КАЛИБРОВКА СЕНСОРА",font17);
  text(12,96,"Нажмите на крестик",font15);
  text(12,121,"и отпустите экран",font15,MUTED);
  int x=step==1?299:20,y=step==2?219:20;
  canvas.drawLine(x-9,y,x+9,y,COLORS[0]);canvas.drawLine(x,y-9,x,y+9,COLORS[0]);canvas.drawCircle(x,y,12,COLORS[0]);canvas.pushSprite(0,0);
}
void calibrate() {
  while(true) {
    float rx[3],ry[3];
    for(int i=0;i<3;++i) {
      while(touch.touched())delay(20);
      delay(150);calibrationScreen(i);
      int n=0;long sumX=0,sumY=0;
      while(n<9) {if(touch.touched()){TS_Point p=touch.getPoint();if(p.z>200){sumX+=p.x;sumY+=p.y;++n;}}delay(20);}
      rx[i]=sumX/9.0;ry[i]=sumY/9.0;
      while(touch.touched())delay(20);
    }
    float det=rx[0]*(ry[1]-ry[2])+rx[1]*(ry[2]-ry[0])+rx[2]*(ry[0]-ry[1]);
    if(fabs(det)<10000)continue;
    auto coefficients=[&](float v0,float v1,float v2,float& a,float& b,float& c) {
      a=(v0*(ry[1]-ry[2])+v1*(ry[2]-ry[0])+v2*(ry[0]-ry[1]))/det;
      b=(v0*(rx[2]-rx[1])+v1*(rx[0]-rx[2])+v2*(rx[1]-rx[0]))/det;
      c=(v0*(rx[1]*ry[2]-rx[2]*ry[1])+v1*(rx[2]*ry[0]-rx[0]*ry[2])+v2*(rx[0]*ry[1]-rx[1]*ry[0]))/det;
    };
    coefficients(20,299,20,calibration.ax,calibration.bx,calibration.cx);
    coefficients(20,20,219,calibration.ay,calibration.by,calibration.cy);
    prefs.putBytes("affine",&calibration,sizeof(calibration));break;
  }
  core.changed=true;
}
void touchInput() {
  bool down=touch.touched();
  if(!down){if(sliderDrag)requestGraph();wasTouch=false;sliderDrag=false;return;}
  TS_Point p=touch.getPoint();if(p.z<200)return;
  int x=int(calibration.ax*p.x+calibration.bx*p.y+calibration.cx+0.5f);
  int y=int(calibration.ay*p.x+calibration.by*p.y+calibration.cy+0.5f);
  if(x<0||x>=320||y<0||y>=240)return;
  if(activeTab==2 && (sliderDrag || (!wasTouch&&y>=145&&y<177))) {
    sliderDrag=true;int d=sliderDays(x);if(days!=d){days=d;core.expected=0;core.transaction=0;core.graph.valid=false;core.changed=true;}
  } else if(!wasTouch) {
    int tab=tabAt(x,y);
    if(tab>=0 && tab!=activeTab){activeTab=tab;core.graph.valid=false;core.changed=true;requestGraph();}
    else if(activeTab==1 && y>=26&&y<57){const int options[]={5,15,30,60};minutes=options[clamp((x-8)/78,0,3)];requestGraph();}
    else if(activeTab==1 && y>=63&&y<94){int i=clamp((x-8)/104,0,2);visible[i]=!visible[i];core.changed=true;}
    else if(activeTab==2 && y>=27&&y<58){metric=clamp((x-8)/104,0,2);requestGraph();}
  }
  wasTouch=true;
}
void setup() {
  Serial.setRxBufferSize(4096);
  Serial.begin(115200);
  for(int pin:{4,16,17}){pinMode(pin,OUTPUT);digitalWrite(pin,HIGH);}
  pinMode(26,OUTPUT);digitalWrite(26,LOW);
  tft.init();tft.setRotation(1);pinMode(21,OUTPUT);digitalWrite(21,HIGH);
  canvas.setColorDepth(16);
  if(!canvas.createSprite(320,240)){canvas.setColorDepth(8);if(!canvas.createSprite(320,240)){tft.fillScreen(TFT_RED);while(true)delay(1000);}}
  touchSPI.begin(25,39,32,33);touch.begin(touchSPI);touch.setRotation(0);
  prefs.begin("pcmonitor",false);
  bool valid=prefs.getBytesLength("affine")==sizeof(calibration);
  if(valid){prefs.getBytes("affine",&calibration,sizeof(calibration));const float* f=reinterpret_cast<const float*>(&calibration);for(int i=0;i<6;++i)if(!isfinite(f[i]))valid=false;}
  delay(200);if(!valid||touch.touched())calibrate();
  paint();
}
void loop() {
  uint32_t now=millis();
  while(Serial.available()) {
    int c=Serial.read();
    if(c=='\n') {
      if(!rxOverflow&&rxSize){rxBuffer[rxSize]=0;bool wasAck=core.acknowledged;core.process(rxBuffer,now);if(!wasAck&&core.acknowledged)requestGraph();}
      rxSize=0;rxOverflow=false;
    } else if(c!='\r') {
      if(c<32 || c>126 || rxSize>=MAX_FRAME-1)rxOverflow=true;
      else if(!rxOverflow)rxBuffer[rxSize++]=char(c);
    }
  }
  if(now-lastHello>=2000 || lastHello==0){char body[64];snprintf(body,sizeof(body),"HELLO,1,%08lX",(unsigned long)(ESP.getEfuseMac()&0xffffffff));sendBody(body);lastHello=now;}
  bool online=core.online(now);if(online!=wasOnline){wasOnline=online;core.changed=true;}
  touchInput();
  if(activeTab>0 && core.acknowledged && !sliderDrag) {
    uint32_t interval=core.graph.valid?(activeTab==1?10000:60000):3000;
    if(now-lastRequest>=interval)requestGraph(false);
  }
  if(core.changed && now-lastPaint>=70)paint();
  delay(3);
}
