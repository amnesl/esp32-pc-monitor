#pragma once
#include <stdint.h>
#include <vector>
#include <fstream>
#include <cmath>
#include <algorithm>
#define TFT_RED 0xf800
struct TFT_eSPI {void init(){} void setRotation(int){} void fillScreen(int){}};
struct TFT_eSprite {
  int w=0,h=0;std::vector<uint16_t> pixels;
  explicit TFT_eSprite(TFT_eSPI*){}
  void setColorDepth(int){}
  void* createSprite(int width,int height){w=width;h=height;pixels.resize(w*h);return pixels.data();}
  void fillSprite(uint16_t c){std::fill(pixels.begin(),pixels.end(),c);}
  void drawPixel(int x,int y,uint16_t c){if(x>=0&&y>=0&&x<w&&y<h)pixels[y*w+x]=c;}
  void drawFastHLine(int x,int y,int n,uint16_t c){for(int i=0;i<n;++i)drawPixel(x+i,y,c);}
  void fillRect(int x,int y,int ww,int hh,uint16_t c){for(int j=0;j<hh;++j)drawFastHLine(x,y+j,ww,c);}
  void fillRoundRect(int x,int y,int ww,int hh,int r,uint16_t c){
    for(int j=0;j<hh;++j)for(int i=0;i<ww;++i){int xx=i<r?r-i-1:(i>=ww-r?i-(ww-r):0);int yy=j<r?r-j-1:(j>=hh-r?j-(hh-r):0);if(xx*xx+yy*yy<=r*r)drawPixel(x+i,y+j,c);}
  }
  void fillCircle(int x,int y,int r,uint16_t c){for(int j=-r;j<=r;++j)for(int i=-r;i<=r;++i)if(i*i+j*j<=r*r)drawPixel(x+i,y+j,c);}
  void drawCircle(int x,int y,int r,uint16_t c){for(int i=0;i<360;++i){double a=i*3.141592653589793/180;drawPixel(x+int(r*std::cos(a)),y+int(r*std::sin(a)),c);}}
  void drawLine(int x,int y,int xx,int yy,uint16_t c){int dx=abs(xx-x),sx=x<xx?1:-1,dy=-abs(yy-y),sy=y<yy?1:-1,err=dx+dy;while(true){drawPixel(x,y,c);if(x==xx&&y==yy)break;int e=2*err;if(e>=dy){err+=dy;x+=sx;}if(e<=dx){err+=dx;y+=sy;}}}
  void pushSprite(int,int){}
  void save(const char* path){std::ofstream f(path,std::ios::binary);f<<"P6\n"<<w<<" "<<h<<"\n255\n";for(auto c:pixels){unsigned char rgb[3]={static_cast<unsigned char>(((c>>11)&31)*255/31),static_cast<unsigned char>(((c>>5)&63)*255/63),static_cast<unsigned char>((c&31)*255/31)};f.write(reinterpret_cast<char*>(rgb),3);}}
};
