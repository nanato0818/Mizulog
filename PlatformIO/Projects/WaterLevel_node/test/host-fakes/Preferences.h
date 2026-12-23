#pragma once
#include <cstdint>
#include <cstring>
#include <string>
#include <map>
#include <vector>
class Preferences {
 std::string name;
 public:
 inline static std::map<std::string,std::vector<unsigned char>> data;
 inline static int writes=0;inline static bool fail=false;
 bool begin(const char *n,bool){name=n;return true;}
 size_t getBytesLength(const char *k){return data[name+k].size();}
 size_t getBytes(const char *k,void *out,size_t size){auto &b=data[name+k];if(b.size()!=size)return 0;memcpy(out,b.data(),size);return size;}
 size_t putBytes(const char *k,const void *value,size_t size){++writes;if(fail)return 0;auto b=(const unsigned char*)value;data[name+k]={b,b+size};return size;}
};
