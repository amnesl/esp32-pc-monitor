#pragma once
#include <cstring>
struct Preferences {
  void begin(const char*,bool){}
  size_t getBytesLength(const char*){return 24;}
  size_t getBytes(const char*,void* ptr,size_t n){float identity[6]={1,0,0,0,1,0};memcpy(ptr,identity,n);return n;}
  size_t putBytes(const char*,void*,size_t n){return n;}
};
