#include <cassert>
#include "distance_reader.h"
void frame(DistanceReader &reader, uint16_t value, uint32_t time, bool corrupt = false) {
  const uint8_t hi = value >> 8, lo = value & 0xFF;
  reader.feed(0xFF, time); reader.feed(hi, time);
  reader.feed(lo, time);
  reader.feed(uint8_t(0xFF + hi + lo + (corrupt ? 1 : 0)), time);
}
int main() {
  DistanceReader reader;
  assert(!reader.reading(0).valid);
  frame(reader, 1000, 100);
  frame(reader, 1002, 200);
  assert(!reader.reading(200).valid);
  frame(reader, 4000, 300);
  assert(reader.reading(300).median == 1002); // Reject an outlier via median.
  frame(reader, 900, 400, true);
  frame(reader, 1001, 500);
  assert(reader.checksumErrors > 0 && reader.reading(500).median == 1001);
  frame(reader, 0x03FF, 600); // FF is legal inside a frame, not just a header.
  assert(reader.reading(600).latest == 1023);
  frame(reader, 29, 700);
  frame(reader, 4501, 800);
  assert(reader.rangeErrors == 1);
  assert(!reader.reading(2601).valid); // Old measurements must not be sent as current.
  reader.feed(0xFF, 3000); reader.feed(0x12, 3001);
  frame(reader, 4500, 3100); // Partial frame timeout and resync.
  frame(reader, 4500, 3200); frame(reader, 4500, 3300);
  assert(reader.reading(3300).valid && reader.reading(3300).median == 4500);
  DistanceReader near;
  frame(near,10,100);frame(near,10,200);frame(near,10,300);
  assert(near.reading(300).valid);auto nd=near.diagnostic(300);
  assert(nd.hasRaw&&nd.raw==10&&nd.state==0&&near.rangeErrors==0&&nd.hasValid);
  frame(near,500,400,true);assert(near.diagnostic(400).raw==10); // corrupt frame never becomes raw evidence.
  assert(near.diagnostic(3000).state==3); // silence is not proximity.
  near.feed(0xff,3100);assert(near.diagnostic(3100).state==4); // bytes without a fresh verified frame.
  frame(near,4501,3200);assert(near.diagnostic(3200).state==2);
  DistanceReader never;assert(!never.diagnostic(0).hasRaw&&never.diagnostic(0).state==3);
  DistanceReader wrapped;
  frame(wrapped, 500, 0xFFFFFFF0u);
  frame(wrapped, 501, 20);
  frame(wrapped, 502, 120);
  assert(wrapped.reading(120).median == 501); // millis wraparound.
}
