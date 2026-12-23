#include <cassert>
#include <iostream>
#include "level_policy.h"
int main(){
 Water::Calibration c;c.count=2;c.points[0]={30,100};c.points[1]={459,0};
 int64_t at;unsigned valid;uint32_t period;size_t failures=0,normal=0;
 while(std::cin>>at>>valid>>period){
   const auto until=Water::failureFullUntil(valid!=0,c,at,period);
   if(valid){assert(until==0);++normal;}
   else{assert(Water::failureFullActive(at,until,at));
        assert(!Water::failureFullActive(at,until,until));
        assert(!Water::failureFullActive(at,until,until+86400));++failures;}
 }
 std::cout<<"normal="<<normal<<" explicit_failures="<<failures<<" silence_expiry=PASS\n";
}
