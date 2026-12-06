#pragma once
#include <stdint.h>
#include "SPI.h"
struct TS_Point {int16_t x=0,y=0,z=1000;};
struct XPT2046_Touchscreen {
  bool down=false;
  TS_Point point;
  XPT2046_Touchscreen(int,int){}
  bool begin(SPIClass&){return true;}
  void setRotation(int){}
  bool touched(){return down;}
  TS_Point getPoint(){return point;}
};
