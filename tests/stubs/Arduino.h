#pragma once
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <string>
#include <vector>
#define HIGH 1
#define LOW 0
#define OUTPUT 1
static uint32_t fakeMillis=10000;
inline uint32_t millis(){return fakeMillis;}
inline void delay(int n){fakeMillis+=n;}
inline void pinMode(int,int){}
inline void digitalWrite(int,int){}
struct SerialStub {
  std::vector<std::string> sent;
  void begin(int){}
  void setRxBufferSize(int){}
  int available(){return 0;}
  int read(){return -1;}
  template<class... Args> void printf(const char* fmt,Args... args){char b[256];snprintf(b,sizeof(b),fmt,args...);sent.push_back(b);}
};
static SerialStub Serial;
struct EspStub {uint64_t getEfuseMac(){return 2432;}};
static EspStub ESP;
