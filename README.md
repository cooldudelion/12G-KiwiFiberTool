# 12G-KiwiFiberTool
ESP32 Blackmagic Fibre/SFP Module Power Meter &amp; Diagnostic Tool

12G KiwiFiberTool
ESP32 Blackmagic Fibre/SFP Module Power Meter & Diagnostic Tool

![](https://github.com/cooldudelion/12G-KiwiFiberTool/blob/main/images/image8.jpg)


Demo Video: To be added

Build Instructions  
Devices Used/Parts:
BMD 12G Optical Mini Converter
ESP32-C6-Touch-LCD-1.47
3D Printed Case
4x M2x6mm (or 5mm) screws
Circuit Board Trace Wire or similar
MicroSD Formatted as FAT32
Small Flat Magnets

![](https://github.com/cooldudelion/12G-KiwiFiberTool/blob/main/images/image13.jpg)
![](https://github.com/cooldudelion/12G-KiwiFiberTool/blob/main/images/image1.jpg)

Soldering/Build:
Blackmagic handily exposes the I2C bus SDA and SCL pins on the board via these 2 resistors next to the SFP cage. Solder 4 wires as seen in the photos to the correct pins labeled on the ESP32-C6 using small trace wire, ensure you have enough length to reach the ESP32. I recommend taking the entire board out of the metal case to allow easier access to the 2 centre resistors (referred to as SDA and SCL in the photo below, the SFP cage has been taken off in this photo but would be at the top half of the photo), keep in mind the wires MUST be soldered to the side of the resistor closer to the SFP cage, the other side will not work. 

![](https://github.com/cooldudelion/12G-KiwiFiberTool/blob/main/images/image7.jpg)

Once this is complete I recommend adding hot glue to each solder point to help add strength as it’s easy to rip them off when removing the top. Once all is soldered I recommend flashing and booting the ESP32 to and ensuring it can read an SFP in case SDA & SCL have been swapped. Note that the trace wire seen in these photos has an enamel coating, something slightly thicker with real insulation would be recommended. 

![](https://github.com/cooldudelion/12G-KiwiFiberTool/blob/main/images/image6.jpg)

Now is also a good time to put your SD card (formatted as FAT32) in the TF card slot on the ESP32, however the ESP32 will run fine without an SD card it just wont remember the graph data on reboot.  


Can also put in the flat magnets into the 3D printed case to be able to clip to portable test monitors 

![](https://github.com/cooldudelion/12G-KiwiFiberTool/blob/main/images/image9.jpg)
![](https://github.com/cooldudelion/12G-KiwiFiberTool/blob/main/images/image10.jpg)


Notes about powering the device
Keep in mind that by connecting it up in this way when the device is powered by the USB C port on the ESP32 it will backfeed power back into the board. I haven't found any downside to this. We did run a test with a Phabrix and it seems to video fine over the course of 15 minutes or so. I can say that it seems safe to power it via both the USB C port and, or the barrel port at the same time. Haven't done extended testing on this however.

Flashing The ESP32:
Download python and then esptool.py using,
pip3 install esptool
Download the .bin firmware file from, https://drive.google.com/file/d/19G1lxxYXB_NCwhCQkHXaM1qF7gOrZ90E/view?usp=sharing
Erase Flash of ESP32,
esptool.py erase_flash
Upload .bin firmware file to esp32 flash, (Replace `/dev/tty.usbmodem101` with your specific COM port on Windows, e.g., `COM3` and same with the path to the .bin firmware/)
python3 -m esptool --port /dev/tty.usbmodem101 --baud 115200 write_flash 0x0 V1_BMD_Meter_Firmware.bin
If all went well you should see the main screen or error reading sfp screen

Generic flashing instructions and troubleshooting can be found at https://micropython.org/download/ESP32_GENERIC_C6/
https://docs.espressif.com/projects/esptool/en/latest/esp32c6/ 





Software User Manual:
EEPROM & DDM:
To help understand the reading of the SFP I will first briefly explain the difference between EEPROM and DDM. 

In short DDM (Digital Diagnostic Monitoring) (sometimes also referred to as DOM Digital Optical Monitoring) is the real time data values reported by the SFP, there are 5 of them, laser RX level, laser TX level, SFP temperature, Voltage and TX laser mA bias. Along with these values there are associated alarm and warning flags for each value reported by the SFP. Throughout the whole device any realtime metrics displayed will change colour based on the alarm/warning flags, yellow for warning and red for alarm. These alarms fall into ranges and are also reported by the DDM data and can be seen in the Alarms and Warning Thresholds screen for each real time metric.

The other half of the data is stored in the EEPROM (Electrically Erasable Programmable Read-Only Memory). This is where things like Vendor, Compliance Code, TX wavelength, etc are stored. I believe this is the data that vendors use to vendor lock their SFPs for certain devices and this is the data that devices like and including the SFP Wizard from Ubiquiti change and read.

More info on specifics of both DDM and EEPROM can be found in the SFF-8472 document at www.snia.org/technology-communities/sff/specifications which served as an excellent reference for how to decode the data when developing this device.

At the time of writing I believe this EEPROM data is present on all SFPs but will have to run more tests to be sure. Keep in mind that this data is read only once when the SFP is plugged in to save ESP32 CPU time. 

Please keep in mind, some cheaper SFPs don't support DDM meaning you will only get a readout of the EEPROM data. This includes the stock Blackmagic Design 3G BD SFP Optical Module that comes with the bmd fibre converter. I repeat, the Blackmagic 3G SFP does NOT support DDM, therefore you will not get a laser rx level from it and must purchase another 3G SFP however, the device will happily read any SFP that supports DDM but the video encode and decode may be unreliable if it’s not a pathological rated SFP.

![](https://github.com/cooldudelion/12G-KiwiFiberTool/blob/main/images/image12.jpg)

Main Screen
This is the default screen the device will boot up in when it has a SFP with valid DDM data. You can tap the touch screen to go between pages. 

DDM/Realtime metrics:
At the top we have the reported fibre RX and TX level measured in DBM on the right side and represented more clearly on a graphical bar that goes from -40 DBM to 0 DBM. Keep in mind the TX bar is drawn once when loading the screen to help make the RX bar more responsive.
50c: This value is filled with the SFPs reported temperature measured in celsius
3.3V: This value is filled with the SFPs reported voltage 
24mA:
This value is filled with the SFPs reported transmit milliamps bias. As I understand it the SFP has a target tx level it wants to hit and it may have to increase the bias voltage to the TX laser to hit this, if this value is partially high it can indicate that the SFP may be old/dying. 
This article has an excellent explanation of SFP reliability and more about tx bias mA.
https://www.link-pp.com/resources/technical-specs/sfp-dom-explained/

RX-mW 0.13:
This value is filled with the SFPs reported fibre RX level measured in milliwatts, this value will always match the top RX DBM value. This is put here to help show the operator the relationship between DBM and milliwatts, in addition a traditional power meter would provide 2 decimal places of precision in a normal db power reading, the DDM only provides whole values for this metric however the inclusion of RX in mW provides another metric of RX power level with additional precision. 
.

EEPROM/Static Values:
1000BASE-LX: Next we have the most relevant transceiver compliance code listed, often something like 1000BASE-LX. A list of these can be found in the SFF-8472 document at www.snia.org/technology-communities/sff/specifications or in the source code. 
1310NM: This value will be filled with the SFPs reported transmit wavelength measured in nano  meters 
10KM: This value will be filled with the SFPs reported reach spec measured in meters for multi mode or kilometers for single mode SFPs.
FS: This value will be filled with the SFPs reported vendor/manufacturer.

![](https://github.com/cooldudelion/12G-KiwiFiberTool/blob/main/images/image3.jpg)

Graph Screen
This is the real time graph screen, it displays the RX level over the last 5 minutes, its 300 pixels wide so each x axis pixel represents 1 second, It ranges from 0 DBM to -30 DBM and will colour the graph based on the SFP that is plugged in (RX alarm and warning ranges can be seen on the Alarms and Warning Thresholds screen). The RX value is recorded every second regardless if the device is on this screen. If any value over 0db will be capped on the graph to the top but will show colour info of the value. The last 5 minutes of RX graph data is stored on the SD card every 10 seconds. This data can be reset/erased by pressing and holding the screen. 

Every time this screen is loaded it will read from the SD card the last 5 minutes of data. If no SD card is detected when the device boots it will only draw the recorded values from RAM/starting from when the device has been turned on.

![](https://github.com/cooldudelion/12G-KiwiFiberTool/blob/main/images/image2.jpg)

Additional EEPROM Data
This screen displays additional information about the reported EEPROM data values from the SFP. The following values are, Part Number, Serial Number, Manufacturer Revision and a list of transceiver compliance codes reported by the SFP in small font, A list of these can be found in the SFF-8472 document at www.snia.org/technology-communities/sff/specifications. 

![](https://github.com/cooldudelion/12G-KiwiFiberTool/blob/main/images/image5.jpg)

Alarms and Warning Thresholds 
This screen displays additional information about the reported DDM metrics alarm and warning thresholds for each metrics, aka if the RX value goes above -2 the alarm flag for RX is set to on or -3 for the warning flag. So therefore this SFP reports an ok range is anything in -3 to -21 same for all the other metrics. Keep in mind this is what the SFP plugged into the device reports, correct ranges will vary based on what the SFP is designed for.

![](https://github.com/cooldudelion/12G-KiwiFiberTool/blob/main/images/image11.jpg)

SFP Read Error
This is the SFP Error Screen, If no SFP is plugged in/If no DDM or EEPROM is detected on the I2C bus it will display this screen. Note the ESP32 MCU temp at the top, flashing “Error Reading SFP” text and credits, build version and date at the bottom.

![](https://github.com/cooldudelion/12G-KiwiFiberTool/blob/main/images/image4.jpg)

DDM Not Supported
Some SFPs may only have EEPROM data and not support DDM, if this is detected the device will display this screen. These are the most relevant EEPROM data values except the manufacturer revision due to limited screen space. Note that on this SFP (an SFP copper transceiver module) the reported wavelength is 65535 NM and distance is 1000M, obviously not real values.



Parts List (NZD)












QT | Hrs
Unit (excl gst)
Sub Total
Link
BMD Mini Converter Optical Fibre 12G SDI
1
268.7
268.7
https://www.rubbermonkey.co.nz/Blackmagic-Design-Mini-Converter-Optical-Fibre-12G-SDI?gad_source=1&gad_campaignid=17335841265&gbraid=0AAAAADzwWnv4V3QL607qeDgzLhWp5h1cb&gclid=CjwKCAjw-rTUBhAiEiwADv8gBOG8DhPzsde78jpFSnxXJpsrDRWnB_pcb9kasqmq4hLsA667YoBdehoCs-gQAvD_BwE
ESP32-C6-Touch-LCD-1.47
1
37.85
37.85
https://www.aliexpress.com/item/1005008207509770.html?spm=a2g0o.order_list.order_list_main.22.6e801802y0Z3nG
Netac P500 microSDHC - 16GB
1
14.13
14.13
https://www.pbtech.co.nz/product/MEMNTA30719/Netac-P500-microSDHC-Memory-Card---16GB-Includes-A
SDI-CWDM-SFP3G-10 (SM SFP)
1
155
155
https://www.fs.com/au/products/64584.html?now_cid=2757
MM SFP Optional
1


0


Power Cable 7CM USB C
1
7.06
7.06
https://www.aliexpress.com/item/1005012564965155.html?spm=a2g0o.order_list.order_list_main.11.66941802S0VhSE
PowerBank
1
45
45
https://www.pbtech.co.nz/product/BAPRRS47051/RockRose-Phenomenon-5000mAh-20W-1-Output-Ultra-Sli
3D Printing (Cover & Case)
1
10
10


Everhang 15 x 15mm Rare Earth Square
1
12.57
12.57
https://www.bunnings.co.nz/everhang-15-x-15mm-rare-earth-square-adhesive-magnet-10-pack_p0519733
























Total exGST
550.31














Credits 
Big credit to my co worker Ash who came up with the original idea/concept for this device based on another project as well as the 3D printed case design, UI design assistance, the choice of the ESP32-C6 Touch and making the demo video for it.

Big thanks to, russhughes, for the display driver I used to program this. 

Thanks so much to, oakkar7, for the hackaday article which gave Ash the original idea and also assisted us in setting up the prototype/proving the idea. https://hackaday.io/project/21599/logs?sort=oldest 

Thanks for reading through the manual and using this device, it has been a very enjoyable winter project and I have learnt a lot. I hope this device helps you troubleshoot all your problems away.

Maybe one day I'll make a V2 with support to read and flash the EEPROM of SFP modules similar to the SFP Wizard but storing multiple profiles and once and connecting to your phone/laptop to load/download them over wifi.
























