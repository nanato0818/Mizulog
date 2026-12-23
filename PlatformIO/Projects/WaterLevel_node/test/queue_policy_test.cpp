#include <cassert>
#include <string>
#include "queue_policy.h"
int main(){std::string keys[]={"active","latest1","history","latest2"};auto latest=[](const std::string& k){return k=="latest1"||k=="latest2";};
 assert(Water::evictionCandidate(keys,4,std::string("active"),latest)==2);
 assert(Water::evictionCandidate(keys,2,std::string("active"),latest)==2);
 assert(Water::evictionCandidate(keys,0,std::string("active"),latest)==0);
}
