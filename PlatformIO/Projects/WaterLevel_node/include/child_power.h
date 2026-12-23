#pragma once
#include <driver/gpio.h>
#include <algorithm>
namespace ChildPower {
constexpr gpio_num_t gate=GPIO_NUM_1;
#if WATER_NODE==1
constexpr gpio_num_t rx[]={GPIO_NUM_43,GPIO_NUM_44};
constexpr uint8_t adc=13; // Plus D17, independent 1S cell, 100k + 100k
static_assert(D0==gate && D6==rx[0] && D7==rx[1],"Wrong board");
#elif WATER_NODE==2
constexpr gpio_num_t rx[]={GPIO_NUM_43};
static_assert(D0==gate && D6==rx[0],"Wrong board");
#else
#error Unknown sensor power wiring
#endif
inline void prepare(){
  // Open drain: Wio shares this line with its button and external pull-up.
  gpio_set_level(gate,1);
  gpio_set_direction(gate,GPIO_MODE_INPUT_OUTPUT_OD);
  gpio_set_pull_mode(gate,GPIO_PULLUP_ONLY);
  gpio_deep_sleep_hold_dis();
  gpio_hold_dis(gate);
  for(auto pin:rx) gpio_hold_dis(pin);
}
inline void start(){
#if WATER_NODE==1
  analogReadResolution(12);
  analogSetPinAttenuation(adc,ADC_11db);
#endif
  gpio_set_level(gate,0);
}
inline void stop(){
  for(auto pin:rx){
    gpio_reset_pin(pin);
    gpio_set_direction(pin,GPIO_MODE_INPUT);
    gpio_set_pull_mode(pin,GPIO_PULLDOWN_ONLY);
    gpio_hold_en(pin);
  }
  gpio_set_level(gate,1);
  delay(2);
  gpio_hold_en(gate);
  gpio_deep_sleep_hold_en();
  Serial.printf("MOSFET off requested D0=%d\n",gpio_get_level(gate));
}
#if WATER_NODE==1
inline unsigned measure(){
  unsigned values[31];
  analogReadMilliVolts(adc);
  for(auto &v:values){delay(2);v=analogReadMilliVolts(adc);}
  std::sort(values,values+31);
  const unsigned mv=values[15],spread=values[28]-values[2];
  Serial.printf("MOSFET on requested D0=%d D17=%u mV spread=%u mV ",gpio_get_level(gate),mv,spread);
  if(spread>80 || mv<1100 || mv>2150){
    Serial.println("BATTERY_UNSTABLE_OR_RANGE");
    return 0;
  }
  Serial.printf("BATTERY_1S=%u mV\n",2*mv);
  return 2*mv;
}
#endif
}
