#include <SPI.h>
#include <RF24.h>

RF24 radio(7, 8); // CE, CSN

// Широковещательный адрес
const uint8_t broadcastAddr[5] = {0xE7, 0xE7, 0xE7, 0xE7, 0xE7};

struct DataPacket {
  uint16_t val[4];
};

void setup() {
  delay(200);             // ждем стабилизации питания
  pinMode(7, OUTPUT);
  digitalWrite(7, LOW);   // CE вниз
  radio.begin();           // инициализация
  radio.powerUp();         // включаем модуль
  radio.setPALevel(RF24_PA_LOW);
  radio.setDataRate(RF24_250KBPS);
  radio.setCRCLength(RF24_CRC_16);
}

void loop() {
  DataPacket data;
  data.val[0] = analogRead(A0);
  data.val[1] = analogRead(A1);
  data.val[2] = analogRead(A2);
  data.val[3] = analogRead(A3);

  radio.write(&data, sizeof(data)); // без ACK
  delay(50);
}
