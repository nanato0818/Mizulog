#include <cassert>
#include <string>
#include "upload_schedule.h"
int main(){
  Water::LatestUploads<std::string> q;unsigned node=0;std::string key;uint32_t generation=0;
  assert(!q.next(0,node,key,generation));
  q.received(1,"old");assert(q.next(0,node,key,generation)&&key=="old");
  auto oldGeneration=generation;
  q.received(1,"new");q.finished(1,oldGeneration,false,10);
  assert(q.contains("new")&&!q.contains("old"));
  assert(q.next(10,node,key,generation)&&key=="new");
  q.received(2,"single");
  assert(q.next(10,node,key,generation)&&node==2&&key=="single");
  q.finished(node,generation,true,10);
  assert(q.next(11,node,key,generation)&&node==1&&key=="new");
  q.finished(node,generation,false,11);assert(!q.next(12,node,key,generation));
  assert(!q.contains("new")&&q.contains("single"));
  assert(q.next(5010,node,key,generation)&&node==2);
  q.finished(node,generation,true,5010);q.received(1,"newer");
  assert(q.next(5011,node,key,generation)&&node==1&&key=="newer");
  q.finished(node,generation,false,5011);
  // Deadlines remain valid across the millis() wrap, with retries capped at 30s.
  q.slots[1].due=0xfffffff0u;q.slots[1].failures=20;
  assert(q.next(0xfffffff0u,node,key,generation));
  q.finished(node,generation,true,0xfffffff0u);
  assert(!q.next(20000,node,key,generation));assert(q.next(30000,node,key,generation));
  q.finished(node,generation,false,30000);
  q.received(1,"after-long-idle",0x90000000u);
  assert(q.next(0x90000000u,node,key,generation)&&node==1);
}
