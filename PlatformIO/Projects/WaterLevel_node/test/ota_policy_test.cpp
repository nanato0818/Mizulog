#include <cassert>
#include "ota_policy.h"
int main(){using namespace Water;
 assert(otaHash("0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"));assert(!otaHash("00"));
 assert(otaPath("https://mizulog-parent-ota-511100781044-ap-northeast-1.s3.ap-northeast-1.amazonaws.com/firmware/parent/a.bin?X-Amz-Credential=abc&X-Amz-Signature=123"));
 assert(!otaPath("https://mizulog-parent-ota-511100781044-ap-northeast-1.s3.ap-northeast-1.amazonaws.com/firmware/parent/a.bin?X-Amz-Credential=a&X-Amz-Signature=b#evil"));
 assert(!otaPath("http://d2zawdpnxdsds2.cloudfront.net/firmware/parent/a.bin"));
 assert(!otaPath("https://evil.example/firmware/parent/a.bin"));
 assert(!otaPath("https://d2zawdpnxdsds2.cloudfront.net/firmware/parent/../a.bin"));
 assert(!otaPath("https://d2zawdpnxdsds2.cloudfront.net/firmware/parent/a.bin?x=1"));
 assert(otaWindow(1800000000,1800000300));assert(!otaWindow(0,300));assert(!otaWindow(1800000000,1799999999));assert(!otaWindow(1800000000,1800000000+8*86400));
}
