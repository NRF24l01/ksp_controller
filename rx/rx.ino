#include <SPI.h>
#include <RF24.h>

RF24 radio(7, 8); // CE, CSN

const uint8_t broadcastAddr[5] = {0xE7, 0xE7, 0xE7, 0xE7, 0xE7};

struct DataPacket {
  uint16_t val[4];
};

void setup() {
  Serial.begin(115200);
  radio.begin();
  radio.setPALevel(RF24_PA_LOW);
  radio.setDataRate(RF24_250KBPS);
  radio.setCRCLength(RF24_CRC_16);
  radio.openReadingPipe(1, broadcastAddr);
  radio.startListening();
}

void loop() {
  if (radio.available()) {
    DataPacket data;
    radio.read(&data, sizeof(data));

    Serial.print(data.val[0]); Serial.print(" ");
    Serial.print(data.val[1]); Serial.print(" ");
    Serial.print(data.val[2]); Serial.print(" ");
    Serial.println(data.val[3]);
  }
}
