import machine
import st7789
import time
import math
import time
import vga1_16x32 as font
import vga1_8x8 as small_font
import struct
import sdcard, os
import esp32


#hello github code nerds, I deeply apologise for how messy this is, its my first actual project, i need to learn classes ik but thanks for taking a look at this anyway 
#all libarys needed for this are included in the .bin firmware (including the C driver for the display from the st7789)

#V1.1 Updates, 
#Updated name to Laser Kiwi, 
#Made graph still draw values above 0db but cap them at the top of the graph and also display warning and alarms colours that are too high
#Print and store EEPROM data of every sfp pluged in automatically on the SD card

#Jul 1st, Added writing and reading to the TF card and limited to only 300 entrys that auto deletes old entyries to get ready to display as a graph
#Jul 2, Added basic graph to display RX values of the last 5 minutes based on the data written the sd card, that displays every minute when writing to the sd card, need to add lines between pixels that are too far apart and log when the esp32 reboots in the rx value list then add a line to the graph as well as clean up how it draws and holds on the drawing
#Jul 22, Added back end code to pull warning and alarm thesholds for all the 5 ddm data metrics and started implementation of a mode selector to prepare for adding more displays and touch to chnage between the displays 
#Jul 24, Finished display for thresholds, finished mode implmetation and added funtions to only draw DDM data (rx dbm, tx dbm, temp c, vcc and tx bias) only when the value chnages in a sucsussful aptment to make it all run faster
#Jul 25, Added and finished display mode for other specs such as supported sfp complicance codes, vender pn, sn and rev
#Jul 29-31 messing with display     drivers and making it work with new touch screen device and added touch screen support 
#Aug 2 few hours making counter for how many cycles are completed per second and fixed bug with the main display running half as fast as it should, make some intresting dicoveries, the avg amount of cpu cycles it takes to draw one ddm metric (pwr bar at full takes 20) (8.33-ish per ddm metic) also only draws the tx bar when the sfp is plugged in to save on cpu cycles
#Aug 3 Finally made C disoplay driver work with a few minor work arounds, unsure what the orginal issue was but whatever, also spend time fixing a few bug due to display driver change 
#Aug 4, fixing my RTFM mistake of not using tft.init() to make the screen turn on/setup correctly (old python driver didnt need this). Cleaned up the graph labels and make it draw lines along with correct red and yellow for the level of the sfp. In the process of atemping to make scrolling work i wanted to have the driver auto wrap around text if it was drawn off screen. In this process i figured out my ORGINAL issues with the driver was be casue i have the wrong res and offsets in the driver hence why it was acting werid! Need to change all Y cords to be offset by -34 :P
#Aug 5-6, Thinking, trying and failing a few times to make the graph scroll one pixel every second for the real time rx graph and now have got it! scroll the screen and redraw all ui elements offset by the scroll amount and re program the blit_buffer command to split the buffer in 2 when needed and send the new buffer at the "start" of the screen 
#Aug 8, added mcu temp to the sfp read error screen  
#Aug 10-13ish, off and on progress, added screen for no ddm support but valud eeprom, also a few drawing optimisations here and there. And wrote the manaul
#Aug 14, exported the hopfully final V1 version and wrote up the manual 


#to read a sfp eeprom data from the sd card
#with open("/sd/SFP1G-LX-31", "rb") as f:
#     print(f.read())

####### Display Driver Config/Setup


try:
    from time import sleep_ms
except ImportError:
    sleep_ms = lambda ms: None
    uint = int
    const = lambda x: x

    class micropython:
        @staticmethod
        def viper(func):
            return func

        @staticmethod
        def native(func):
            return func


_BIT7 = const(0x80)
_BIT6 = const(0x40)
_BIT5 = const(0x20)
_BIT4 = const(0x10)
_BIT3 = const(0x08)
_BIT2 = const(0x04)
_BIT1 = const(0x02)
_BIT0 = const(0x01)

DISPLAY_BAUDRATE = 65000000
SCREEN_WIDTH = 320

spi = machine.SPI(1, baudrate=4000000, polarity=1, phase=1, sck=machine.Pin(1), mosi=machine.Pin(2), miso=machine.Pin(3)) 
#Define SPI Bus and setup CS pins for both sd card and lcd display 
sd_cs = machine.Pin(4, machine.Pin.OUT)
lcd_cs = machine.Pin(14, machine.Pin.OUT)
bl_pin = machine.Pin(23)
lcd_dc = machine.Pin(15, machine.Pin.OUT)
lcd_reset_pin = machine.Pin(22, machine.Pin.OUT)

tft = st7789.ST7789( 
        spi,
        SCREEN_WIDTH,
        182, #10 extra pixel to allow the driver to slightly over draw to allow more text to fit on the screen n stuff
        reset=lcd_reset_pin,
        cs=lcd_cs,
        dc=lcd_dc,
        backlight=machine.Pin(23, machine.Pin.OUT),
        rotation=1
)


tft.offset(0, 34)

tft.init()

tft.madctl(0x28)

tft.inversion_mode(False)



backlight_pwm = machine.PWM(bl_pin)
backlight_pwm.freq(1000)
backlight_pwm.duty_u16(32767) # Out of 65535 total range

tft.fill(0)

#######


def write_EEPROM_data_to_sd_card(eeprom_data, name, raise_exption=False):
    if DISABLE_RX_LOGGING == False:
        stored_sfp_profiles = os.listdir('/sd')
        print(stored_sfp_profiles)
        if name in stored_sfp_profiles:
            return
        try:
            with open(f"/sd/{name}", "w") as f:
                f.write(eeprom_data)
            print(f"Successfully wrote EEPROM SFP {name} to sd card")
        except Exception as e:
            if raise_exption == True:
                raise Exception("Failed to write data to sd card : ", e)
            else:
                print("Failed to write data to sd card : ", e)


def write_rx_data_to_sd_card(data_list, overwrite, raise_exption=False):
    if DISABLE_RX_LOGGING == False:
        if overwrite == True:
            overwrite = "w"
        else:
            overwrite = "a"
        try:
            with open("/sd/data.txt", overwrite) as f:
                for i in data_list:
                    data = str(i) + "\n"
                    f.write(data)
            print("Successfully wrote data to sd card")
        except Exception as e:
            if raise_exption == True:
                raise Exception("Failed to write data to sd card : ", e)
            else:
                print("Failed to write data to sd card : ", e)

def read_rx_data_from_sd_card():
    if DISABLE_RX_LOGGING == False:
        output_list = []
        try:
            with open("/sd/data.txt", "r") as f:
                # Reads the whole file and splits it line-by-line into a list
                print("Reading SD Card Data")
                data_txt_file = f.read().splitlines()
                for i in data_txt_file:
                    output_list.append(float(i))
                return output_list
        except OSError as e:
            print("Failed to read data from the sd card : ", e)

try: #setup sd card and disabled logging and print error if no SD card is detected 
    sd = sdcard.SDCard(spi, sd_cs)
    os.mount(sd, '/sd')
    print(os.listdir('/'))
    print("SD Card mounted successfully")
    DISABLE_RX_LOGGING = False
    spi.init(baudrate=DISPLAY_BAUDRATE) #update spi bus to get fast rendering 

    #Check if the data.text file is there, if not make one
    if read_rx_data_from_sd_card() == None:
        print("No data.txt file on SD Card? Atmepting to make a new one")
        blank_list = [-40]
        write_rx_data_to_sd_card(blank_list, True, True)

except Exception as e:
    print("SD Card error, Is the card formated as fat32? :", e)
    spi.init(baudrate=DISPLAY_BAUDRATE)
    tft.text(font, "SD Card Error", 35, 90, st7789.WHITE)
    tft.text(font, "Logging Disabled", 25, 11, st7789.WHITE)
    DISABLE_RX_LOGGING = True
    time.sleep(2)
    tft.fill(0)




i2c = machine.I2C(scl=machine.Pin(19), sda=machine.Pin(18), freq=250000) #i2c bus for SFP module listening (400000 freq seemed to be stable enough but the touchscreen maybe was having problems running this fast? did manged to get upto 600000 though but touch screen seemed to be picking up more false positives




ddm_dict = {
}
ddm_alarm_dict = {
}
eeprom_dict = {
}
alarm_thres_dict = { #alarms and warnings thresholds dict
} 
rx_value_list = []
old_time = 0
count = 0

active_sfp_compliance_codes = []

data_ddm = b""



#text colours for warnings and alarms pre encoded as RGB
TEXT_COLOUR_RED = 63488 #for alarm 
TEXT_COLOUR_YELLOW = 65504 #for warning
TEXT_COLOUR_WHITE = 65535 #defualt text colour

GRAPH_AND_DATA_STORAGE_WINDOW = 300 
#Time window for the graph to display and for the program to store rx dbm data to a txt file 
#(Measured in second MUST BE DEVISABLE BY 60 SECONDS!)

#Set defualt tect colours
rx_text_colour = temp_text_colour = vcc_text_colour = tx_bias_text_colour = tx_text_colour = TEXT_COLOUR_WHITE 

#################### reset touchscreen controller and setup funtion for it
touchscreen_reset_pin = machine.Pin(10, machine.Pin.OUT)
touchscreen_reset_pin.value(0)
time.sleep_ms(10)
touchscreen_reset_pin.value(1)
time.sleep_ms(50)


################### Setting up and pre calculating colour gradients and creating a bit map for the RX and TX bar
incremnt_list = [0, 0, 0]
colour1 = (31, 0, 0) #Red colour on the left
colour2 = (0, 63, 0) #Green colour on the right
RX_BAR_WIDTH = 220
GRADIENT_ROW_BYTES = b""

for index in range(3):
    difrence = colour1[index] - colour2[index]
    incremnt_list[index] = difrence / RX_BAR_WIDTH

for i in range(RX_BAR_WIDTH):
    
    r = round(colour1[0] - (incremnt_list[0] * i))
    g = round(colour1[1] - (incremnt_list[1] * i))
    b = round(colour1[2] - (incremnt_list[2] * i))
    rgb565 = (r << 11) | (g << 5) | b 

    #bitwise operations to converet the R (0-31), G (0-63) and B (0-31) numbers into the RGB565 format the st7789 libary uses.
    GRADIENT_ROW_BYTES += struct.pack(">H", rgb565)

BLACK_PIXEL_BYTES = struct.pack(">H", st7789.BLACK)

class AXS5106L_Driver:
    """
    Basic touch screen driver for the AXS5106L for the ESP32-C6-Touch-LCD-1.47
    """
    def __init__(self, i2c):
        self.i2c = i2c
    
    def read_touch_i2c_raw(self):
        """
        Return a bytye string of the touch screen driver
        """
        self.i2c.writeto(0x63, bytes([0x01]))
        return self.i2c.readfrom(0x63, 8)
    def is_pressed(self):
        """
        Return true or flase value based on if the touch screen is pressed
        """
        data = self.read_touch_i2c_raw()
        return bool(data[1])


touchScreen = AXS5106L_Driver(i2c)
lock_touch = False


def map_range(value, in_min, in_max, out_min, out_max): #map value from exsisting range to new range then return rounded value
    in_span = in_max - in_min
    out_span = out_max - out_min
    
    return round(out_min + (((value - in_min) / in_span) * out_span))
    
def update_eeprom_dict(print_data=True): #read EEPROM Data and update the corosponding dicts for it
    #Also print a ddm data dump
    global active_sfp_compliance_codes

    data_eeprom = i2c.readfrom_mem(0x50, 0, 127) #Read out EEPROM Data

    vender = ""
    for i in range(20, 35):
        vender = vender + str(chr(data_eeprom[i]))
    eeprom_dict["vender"] = vender.strip()

    #grab the venders part number
    venderPN = ""
    for i in range(40, 55):
        venderPN = venderPN + str(chr(data_eeprom[i]))
    eeprom_dict["vender_part_num"] = venderPN.strip()

    #grab the venders serial number
    venderSN = ""
    for i in range(68, 83):
        venderSN = venderSN + str(chr(data_eeprom[i]))
    eeprom_dict["vender_serial_num"] = venderSN.strip()

    #grab the venders revision number
    venderREV = ""
    for i in range(56, 59):
        venderREV = venderREV + str(chr(data_eeprom[i]))
    eeprom_dict["vender_revision_num"] = venderREV.strip()

    eeprom_dict["sfp_wavelengh"] = (data_eeprom[60] << 8) | data_eeprom[61] #need to confirm if this is tx or rx wavelengh

    transceiver_compliance_codes = {
     "3 7" : "10GBASE-ER", # 10G Ethernet Compliance Codes
     "3 6" : "10GBASE-LRM", # 10G Ethernet Compliance Codes
     "3 5" : "10GBASE-LR", # 10G Ethernet Compliance Codes
     "3 4" : "10GBASE-SR", # 10G Ethernet Compliance Codes
     "3 3" : "1X SX", # InfiniBand Compliance Codes 
     "3 2" : "1X LX", # InfiniBand Compliance Codes 
     "3 1" : "1X Copper Active", # InfiniBand Compliance Codes 
     "3 0" : "1X Copper Passive", # InfiniBand Compliance Codes 
     "4 7" : "ESCON MMF, 1310 nm l", #ESCON Compliance Codes 
     "4 6" : "ESCON SMF, 1310 nm L", #ESCON Compliance Codes 
     "4 5" : "OC-192, SX", #SONET Compliance Codes
     "4 4" : "SONET reach b2 ", #SONET Compliance Codes
     "4 3" : "SONET reach b2 ", #SONET Compliance Codes
     "4 2" : "OC-48, LX", #SONET Compliance Codes
     "4 1" : "OC-48, inter. reach", #SONET Compliance Codes
     "4 0" : "OC-48, SX", #SONET Compliance Codes
     "5 7" : None, #SONET Compliance Codes
     "5 6" : "OC-12, SM, LX", #SONET Compliance Codes
     "5 5" : "OC-12, SM, inter. reach", #SONET Compliance Codes
     "5 4" : "OC-12, SX", #SONET Compliance Codes
     "5 3" : None, #SONET Compliance Codes
     "5 2" : "OC-3, SM, LX", #SONET Compliance Codes
     "5 1" : "OC-3, SM, inter. reach", #SONET Compliance Codes
     "5 0" : "OC-3, SX", #SONET Compliance Codes
     "6 7" : "BASE-PX", #Ethernet Compliance Codes
     "6 6" : "BASE-BX10", #Ethernet Compliance Codes
     "6 5" : "100BASE-FX", #Ethernet Compliance Codes
     "6 4" : "100BASE-LX/LX10", #Ethernet Compliance Codes
     "6 3" : "1000BASE-T", #Ethernet Compliance Codes
     "6 2" : "1000BASE-CX", #Ethernet Compliance Codes
     "6 1" : "1000BASE-LX", #Ethernet Compliance Codes
     "6 0" : "1000BASE-SX", #Ethernet Compliance Codes
     "7 7" : "VLX (V)", #Fibre Channel Link Length
     "7 6" : "SX (S)", #Fibre Channel Link Length
     "7 5" : "Int X (I)", #Fibre Channel Link Length
     "7 4" : "LX (L)", #Fibre Channel Link Length
     "7 3" : "Int X (M)", #Fibre Channel Link Length
     "7 2" : "Swave las Rx (SA)", #Fibre Channel Technology
     "7 1" : "Lwave las (LC)", #Fibre Channel Technology
     "7 0" : "Ele Inter-Encl (EL)", #Fibre Channel Technology
     "8 7" : "Ele Intra-Encl (EL)", #Fibre Channel Technology
     "8 6" : "Swave laz on OFC (SN)", #Fibre Channel Technology
     "8 5" : "Swave laz with OFC (SL)", #Fibre Channel Technology
     "8 4" : "Longwave laser (LL)", #Fibre Channel Technology
     "8 3" : "Active Cable", #SFP+ Cable Technology
     "8 2" : "Passive Cable", #SFP+ Cable Technology
     "8 1" : None, #SFP+ Cable Technology
     "8 0" : None, #SFP+ Cable Technology
     "9 7" : "Twin Axial Pair (TW)", #Fibre Channel Transmission Media
     "9 6" : "Twisted Pair (TP)", #Fibre Channel Transmission Media
     "9 5" : "Miniature Coax (MI)", #Fibre Channel Transmission Media
     "9 4" : "Video Coax (TV)", #Fibre Channel Transmission Media
     "9 3" : "MM, 62.5 um (M6)", #Fibre Channel Transmission Media
     "9 2" : "MM, 50 um (M5, M5E)", #Fibre Channel Transmission Media
     "9 1" : None, #Fibre Channel Transmission Media
     "9 0" : "SM (SM)", #Fibre Channel Transmission Media
     "10 7" : "1200 MBytes/s", #Fibre Channel Speed
     "10 6" : "800 MBytes/s", #Fibre Channel Speed
     "10 5" : "1600 MBytes/s", #Fibre Channel Speed
     "10 4" : "400 MBytes/s", #Fibre Channel Speed
     "10 3" : "3200 MBytes/s", #Fibre Channel Speed
     "10 2" : "200 MBytes/s", #Fibre Channel Speed
     "10 1" : None, #Fibre Channel Speed
     "10 0" : "100 MBytes/s" #Fibre Channel Speed
     }

    data_eeprom_bits = " ".join(f"{byte:08b}" for byte in data_eeprom).split(" ")

    active_sfp_compliance_codes = []

    x = 0
    for byte in data_eeprom_bits:
        y = 7
        for e in list(byte):
            if int(e) == 1:
                cords = str(x) + " " + str(y)
                try:
                    active_sfp_compliance_codes.append(transceiver_compliance_codes[cords])
                except:
                    pass
            if y == -1:
                break
            else:
                y = y - 1
        x = x + 1
        if x == 11:
            break



    try:
        eeprom_dict["ethernet_compliance_code"] = active_sfp_compliance_codes[0]
    except:
        pass


    eeprom_dict["lengh_smf_1km"] = data_eeprom[14] #Length (SMF, 1km)
    eeprom_dict["lengh_smf_0.1km"] = data_eeprom[15] #Length (SMF, 0.1km)
    eeprom_dict["lengh_om2_10m"] = data_eeprom[16] #Length (50 um, OM2) (10m)
    eeprom_dict["lengh_om1_10m"] = data_eeprom[17] #Length (62.5 um, OM1) (10m)
    eeprom_dict["lengh_om4_10m"] = data_eeprom[18] #Length (OM4 or copper cable) (10m)
    eeprom_dict["lengh_om3_10m"] = data_eeprom[19] #Length (OM3) or Cable length, additional (10m)

    if print_data == True:
        print("This SFP supports the following compliance codes:")
        print(active_sfp_compliance_codes)
        for i in eeprom_dict:
            print(i, " : ", eeprom_dict[i])

        print("EEPROM DATA DUMP:")
        print(data_eeprom)
        write_EEPROM_data_to_sd_card(data_eeprom, eeprom_dict["vender_part_num"], False)

    

def update_ddm_dict(): #This processes all the ddm data into somthing useful and puts into a gobal dict
        
        global ddm_dict
        global data_ddm

        data_ddm = i2c.readfrom_mem(0x51, 0, 120)

        
        raw_rx = (data_ddm[104] << 8) | data_ddm[105] #SFP RX MW
        ddm_dict["rx_power_mw"] = raw_rx * 0.0001
        try:
            ddm_dict["rx_power_db_raw"] = 10 * math.log10(ddm_dict["rx_power_mw"])
            ddm_dict["rx_power_db"] = str(round(ddm_dict["rx_power_db_raw"]))
        except ValueError:
            ddm_dict["rx_power_db_raw"] = -40
            ddm_dict["rx_power_db"] = str(-40)




        raw_tx = (data_ddm[102] << 8) | data_ddm[104] #SFP TX MW
        ddm_dict["tx_power_mw"] = raw_tx * 0.0001
        try:
            ddm_dict["tx_power_db_raw"] = 10 * math.log10(ddm_dict["tx_power_mw"])
            ddm_dict["tx_power_db"] = str(round(ddm_dict["tx_power_db_raw"]))
        except ValueError:
            ddm_dict["tx_power_db_raw"] = -40
            ddm_dict["tx_power_db"] = str(-40)


        raw_temp = (data_ddm[96] << 8) | data_ddm[97] #SFP Temp
        ddm_dict["temp_c"] = str(round(raw_temp / 256))

        raw_vcc = (data_ddm[98] << 8) | data_ddm[99] #SFP Voltage
        ddm_dict["vcc"] = str(round(raw_vcc * 0.0001, 1))

        tx_bias_raw = (data_ddm[100] << 8) | data_ddm[101] #tx laser bias 
        ddm_dict["tx_bias_ma"] = str(round(tx_bias_raw / 512))
        if len(ddm_dict["tx_bias_ma"]) == 1:
            ddm_dict["tx_bias_ma"] = " " + ddm_dict["tx_bias_ma"]
def search_for_alarms(): #alalyze alarms from ddm data and return relevent text colours if applicable 

    ################ALARM PROCESSING
    #Dump relevent data into local vars to save on dict look up time

    global data_ddm

    global rx_text_colour 
    global temp_text_colour
    global vcc_text_colour 
    global tx_bias_text_colour
    global tx_text_colour 

    b112 = data_ddm[112]
    b113 = data_ddm[113]
    b116 = data_ddm[116]
    b117 = data_ddm[117]

    any_alarms_or_warnings = (b113 & 0xC0) or (b112 & 0xFF) or (b117 & 0xC0) or (b116 & 0xFF)
    if not any_alarms_or_warnings: # Check binary and if no bits on set all text colours to white and clear previous alarms
                rx_text_colour = temp_text_colour = vcc_text_colour = tx_bias_text_colour = tx_text_colour = 65535 
                ddm_alarm_dict.clear()
    else: #else process the alarm and what it is
        ddm_alarm_dict["temp_high_alarm"] = (b112 >> 7) & 1
        ddm_alarm_dict["temp_low_alarm"] = (b112 >> 6) & 1
        ddm_alarm_dict["temp_high_warning"] = (b116 >> 7) & 1
        ddm_alarm_dict["temp_low_warning"] = (b116 >> 6) & 1
        ddm_alarm_dict["rx_pwr_high_alarm"] = (b113 >> 7) & 1
        ddm_alarm_dict["rx_pwr_low_alarm"] = (b113 >> 6) & 1
        ddm_alarm_dict["rx_pwr_high_warning"] = (b117 >> 7) & 1
        ddm_alarm_dict["rx_pwr_low_warning"] = (b117 >> 6) & 1
        ddm_alarm_dict["vcc_high_alarm"] = (b112 >> 5) & 1
        ddm_alarm_dict["vcc_low_alarm"] = (b112 >> 4) & 1
        ddm_alarm_dict["vcc_high_warning"] = (b116 >> 5) & 1
        ddm_alarm_dict["vcc_low_warning"] = (b116 >> 4) & 1
        ddm_alarm_dict["tx_bias_high_alarm"] = (b112 >> 3) & 1
        ddm_alarm_dict["tx_bias_low_alarm"] = (b112 >> 2) & 1
        ddm_alarm_dict["tx_bias_high_warning"] = (b116 >> 3) & 1
        ddm_alarm_dict["tx_bias_low_warning"] = (b116 >> 2) & 1
        ddm_alarm_dict["tx_pwr_high_alarm"] = (b112 >> 1) & 1
        ddm_alarm_dict["tx_pwr_low_alarm"] = (b112 >> 0) & 1
        ddm_alarm_dict["tx_pwr_high_warning"] = (b116 >> 1) & 1
        ddm_alarm_dict["tx_pwr_low_warning"] = (b116 >> 0) & 1

        if ddm_alarm_dict["rx_pwr_high_alarm"] or ddm_alarm_dict["rx_pwr_low_alarm"]:
            rx_text_colour = TEXT_COLOUR_RED 
        elif ddm_alarm_dict["rx_pwr_high_warning"] or ddm_alarm_dict["rx_pwr_low_warning"]:
            rx_text_colour = TEXT_COLOUR_YELLOW
        else:
            rx_text_colour = TEXT_COLOUR_WHITE
        if ddm_alarm_dict["temp_high_alarm"] or ddm_alarm_dict["temp_low_alarm"]:
            temp_text_colour = TEXT_COLOUR_RED
        elif ddm_alarm_dict["temp_high_warning"] or ddm_alarm_dict["temp_low_warning"]:
            temp_text_colour = TEXT_COLOUR_YELLOW
        else:
            temp_text_colour = TEXT_COLOUR_WHITE
        if ddm_alarm_dict["vcc_high_alarm"] or ddm_alarm_dict["vcc_low_alarm"]:
            vcc_text_colour = TEXT_COLOUR_RED
        elif ddm_alarm_dict["vcc_high_warning"] or ddm_alarm_dict["vcc_low_warning"]:
            vcc_text_colour = TEXT_COLOUR_YELLOW
        else:
            vcc_text_colour = TEXT_COLOUR_WHITE
        if ddm_alarm_dict["tx_bias_high_alarm"] or ddm_alarm_dict["tx_bias_low_alarm"]:
            tx_bias_text_colour = TEXT_COLOUR_RED 
        elif ddm_alarm_dict["tx_bias_high_warning"] or ddm_alarm_dict["tx_bias_low_warning"]:
            tx_bias_text_colour = TEXT_COLOUR_YELLOW
        else:
            tx_bias_text_colour = TEXT_COLOUR_WHITE

        for i in ddm_alarm_dict:
            if ddm_alarm_dict[i] == 1:
                pass
                #print("Alarm/Warnign for : ", i)
def bit16_to_int(byte1, type):
    #convert the 2 bytes encoded in 16-bit signed 2's complement integers in Big-Endian format to the correct base 10 value
    #type controlls what type of data it is. 1 = Temp, 2 = VCC, 3 = Tx Bias mA, 4 = dBm
    byte2 = byte1 + 1
    data = (data_ddm[byte1] << 8) | data_ddm[byte2]
    if type == 1: #Temp
        return ((data ^ 0x8000) - 0x8000) / 256.0
    elif type == 2: #VCC 
        return round(data * 0.0001, 2)
    elif type == 3: #Tx Bias mA
        return round(data / 512)
    elif type == 4: #dBm for tx and rx
        tx_power_mw = data * 0.0001
        tx_power_db = 10 * (math.log(tx_power_mw) * 0.4342944819)
        return round(tx_power_db)
def update_alarm_dict():

    alarm_thres_dict["temp_high_alarm_thres"] = bit16_to_int(0, 1)
    alarm_thres_dict["temp_low_alarm_thres"] = bit16_to_int(2, 1)
    alarm_thres_dict["temp_high_warn_thres"] = bit16_to_int(4, 1)
    alarm_thres_dict["temp_low_warn_thres"] = bit16_to_int(6, 1)

    alarm_thres_dict["vcc_high_alarm_thres"] = bit16_to_int(8, 2)
    alarm_thres_dict["vcc_low_alarm_thres"] = bit16_to_int(10, 2)
    alarm_thres_dict["vcc_high_warn_thres"] = bit16_to_int(12, 2)
    alarm_thres_dict["vcc_low_warn_thres"] = bit16_to_int(14, 2)

    alarm_thres_dict["tx_bias_high_alarm_thres"] = bit16_to_int(16, 3)
    alarm_thres_dict["tx_bias_low_alarm_thres"] = bit16_to_int(18, 3)
    alarm_thres_dict["tx_bias_high_warn_thres"] = bit16_to_int(20, 3)
    alarm_thres_dict["tx_bias_low_warn_thres"] = bit16_to_int(22, 3)

    alarm_thres_dict["tx_pwr_high_alarm_thres"] = bit16_to_int(24, 4)
    alarm_thres_dict["tx_pwr_low_alarm_thres"] = bit16_to_int(26, 4)
    alarm_thres_dict["tx_pwr_high_warn_thres"] = bit16_to_int(28, 4)
    alarm_thres_dict["tx_pwr_low_warn_thres"] = bit16_to_int(30, 4)

    alarm_thres_dict["rx_pwr_high_alarm_thres"] = bit16_to_int(32, 4)
    alarm_thres_dict["rx_pwr_low_alarm_thres"] = bit16_to_int(34, 4)
    alarm_thres_dict["rx_pwr_high_warn_thres"] = bit16_to_int(36, 4)
    alarm_thres_dict["rx_pwr_low_warn_thres"] = bit16_to_int(38, 4)

# Custom Funtions for graph scrolling/blit buffer scrolling #
def blit_buffer_split(buffer, x0, y0, width, height, NON_SCROLLING_WIDTH_ON_LEFT):
    amount_over = (x0 + width - SCREEN_WIDTH)
    if amount_over > width:
        x = x0 - SCREEN_WIDTH + NON_SCROLLING_WIDTH_ON_LEFT
        tft.blit_buffer(buffer, x, y0, width, height)
    elif amount_over > 0:
        amount_over = amount_over * 2
        split_bufferL = bytearray(b'')
        split_bufferR = bytearray(b'')

        increment = (width * 2) - amount_over

        lower_L = 0
        lower_R = increment
        upper_R = increment + amount_over

        for y in range(1, height + 1):
            split_bufferL.extend(buffer[lower_L : lower_R])
            split_bufferR.extend(buffer[lower_R : upper_R])
            lower_L = upper_R
            lower_R = lower_L + increment
            upper_R = lower_L + increment + amount_over

        tft.blit_buffer(split_bufferL, x0, y0, int(width - (amount_over / 2)), height)
        tft.blit_buffer(split_bufferR, NON_SCROLLING_WIDTH_ON_LEFT, y0, int(amount_over / 2), height)
    else:
        tft.blit_buffer(buffer, x0, y0, width, height)
def text(font, text, x0, y0, color=st7789.WHITE, background=st7789.BLACK):
    """
    Draw text on display in specified font and colors. 8 and 16 bit wide
    fonts are supported.

    Args:
        font (module): font module to use.
        text (str): text to write
        x0 (int): column to start drawing at
        y0 (int): row to start drawing at
        color (int): 565 encoded color to use for characters
        background (int): 565 encoded color to use for background
    """
    needs_swap = 0
    fg_color = color if needs_swap else ((color << 8) & 0xFF00) | (color >> 8)
    bg_color = (
        background
        if needs_swap
        else ((background << 8) & 0xFF00) | (background >> 8)
    )

    if font.WIDTH == 8:
        _text8(font, text, x0, y0, fg_color, bg_color)
    else:
        _text16(font, text, x0, y0, fg_color, bg_color)
def _text8(font, text, x0, y0, fg_color=st7789.WHITE, bg_color=st7789.BLACK):
    """
    Internal method to write characters with width of 8 and
    heights of 8 or 16.

    Args:
        font (module): font module to use
        text (str): text to write
        x0 (int): column to start drawing at
        y0 (int): row to start drawing at
        color (int): 565 encoded color to use for characters
        background (int): 565 encoded color to use for background
    """

    for char in text:
        ch = ord(char)
        if (
            font.FIRST <= ch < font.LAST
        ):
            if font.HEIGHT == 8:
                passes = 1
                size = 8
                each = 0
            else:
                passes = 2
                size = 16
                each = 8

            for line in range(passes):
                idx = (ch - font.FIRST) * size + (each * line)
                buffer = _pack8(font.FONT, idx, fg_color, bg_color)
                blit_buffer_split(buffer, x0, y0 + 8 * line, 8, 8, NON_SCROLLING_WIDTH_ON_LEFT)

            x0 += 8
def _text16(font, text, x0, y0, fg_color=st7789.WHITE, bg_color=st7789.BLACK):
    """
    Internal method to draw characters with width of 16 and heights of 16
    or 32.

    Args:
        font (module): font module to use
        text (str): text to write
        x0 (int): column to start drawing at
        y0 (int): row to start drawing at
        color (int): 565 encoded color to use for characters
        background (int): 565 encoded color to use for background
    """

    for char in text:
        ch = ord(char)
        if (
            font.FIRST <= ch < font.LAST
        ):
            each = 16
            if font.HEIGHT == 16:
                passes = 2
                size = 32
            else:
                passes = 4
                size = 64

            for line in range(passes):
                idx = (ch - font.FIRST) * size + (each * line)
                buffer = _pack16(font.FONT, idx, fg_color, bg_color)
                blit_buffer_split(buffer, x0, y0 + 8 * line, 16, 8, NON_SCROLLING_WIDTH_ON_LEFT)
        x0 += 16
@micropython.viper
def _pack8(glyphs, idx: uint, fg_color: uint, bg_color: uint):
    buffer = bytearray(128)
    bitmap = ptr16(buffer)
    glyph = ptr8(glyphs)

    for i in range(0, 64, 8):
        byte = glyph[idx]
        bitmap[i] = fg_color if byte & _BIT7 else bg_color
        bitmap[i + 1] = fg_color if byte & _BIT6 else bg_color
        bitmap[i + 2] = fg_color if byte & _BIT5 else bg_color
        bitmap[i + 3] = fg_color if byte & _BIT4 else bg_color
        bitmap[i + 4] = fg_color if byte & _BIT3 else bg_color
        bitmap[i + 5] = fg_color if byte & _BIT2 else bg_color
        bitmap[i + 6] = fg_color if byte & _BIT1 else bg_color
        bitmap[i + 7] = fg_color if byte & _BIT0 else bg_color
        idx += 1

    return buffer

@micropython.viper
def _pack16(glyphs, idx: uint, fg_color: uint, bg_color: uint):
    buffer = bytearray(256)
    bitmap = ptr16(buffer)
    glyph = ptr8(glyphs)

    for i in range(0, 128, 16):
        byte = glyph[idx]

        bitmap[i] = fg_color if byte & _BIT7 else bg_color
        bitmap[i + 1] = fg_color if byte & _BIT6 else bg_color
        bitmap[i + 2] = fg_color if byte & _BIT5 else bg_color
        bitmap[i + 3] = fg_color if byte & _BIT4 else bg_color
        bitmap[i + 4] = fg_color if byte & _BIT3 else bg_color
        bitmap[i + 5] = fg_color if byte & _BIT2 else bg_color
        bitmap[i + 6] = fg_color if byte & _BIT1 else bg_color
        bitmap[i + 7] = fg_color if byte & _BIT0 else bg_color
        idx += 1

        byte = glyph[idx]
        bitmap[i + 8] = fg_color if byte & _BIT7 else bg_color
        bitmap[i + 9] = fg_color if byte & _BIT6 else bg_color
        bitmap[i + 10] = fg_color if byte & _BIT5 else bg_color
        bitmap[i + 11] = fg_color if byte & _BIT4 else bg_color
        bitmap[i + 12] = fg_color if byte & _BIT3 else bg_color
        bitmap[i + 13] = fg_color if byte & _BIT2 else bg_color
        bitmap[i + 14] = fg_color if byte & _BIT1 else bg_color
        bitmap[i + 15] = fg_color if byte & _BIT0 else bg_color
        idx += 1

    return buffer

def draw_rx_dbm_value(x, y, write_anyway=False): #Draw the rx value on the screen with the corroect data only if it has changed
    global old_rx_pwr
    rx_pwr = ddm_dict["rx_power_db"] + " "
    if rx_pwr == old_rx_pwr and write_anyway == False:
        pass
    else:
        if len(rx_pwr) <= 2:
            rx_pwr = " " + rx_pwr
        text(font, rx_pwr[:3], x, y, rx_text_colour)
        old_rx_pwr = rx_pwr
def draw_rx_dbm_value2(x, y): #Draw the rx value on the screen with the corroect data only if it has changed
    global old_rx_pwr2
    rx_pwr = ddm_dict["rx_power_db"] + " "
    if rx_pwr == old_rx_pwr2:
        pass
    else:
        tft.text(font, rx_pwr[:3], x, y, rx_text_colour)
        old_rx_pwr2 = rx_pwr
def draw_tx_dbm_value(x, y): #Draw the tx value on the screen with the corroect data only if it has changed
    global old_tx_pwr
    tx_pwr = ddm_dict["tx_power_db"] + " "
    if tx_pwr == old_tx_pwr:
        pass
    else:
        if len(tx_pwr) <= 2:
            tx_pwr = " " + tx_pwr
        tft.text(font, tx_pwr[:3] , x, y, tx_text_colour)
        old_tx_pwr = tx_pwr
def draw_temp_c_value(x, y): #Draw the temp c value on the screen with the corroect data only if it has changed
    global old_temp_c
    temp_c = ddm_dict["temp_c"] + "c "
    if temp_c == old_temp_c:
        pass
    else:
        tft.text(font, temp_c[:3], x, y, temp_text_colour)
        old_temp_c = temp_c
def draw_vcc_value(x, y): #Draw the vcc value on the screen with the corroect data only if it has changed
    global old_vcc
    vcc = ddm_dict["vcc"]
    if vcc == old_vcc:
        pass
    else:
        tft.text(font, vcc + "V", x, y, vcc_text_colour)
        old_vcc = vcc
def draw_tx_bias_value(x, y): #Draw the tx bias value on the screen with the corroect data only if it has changed
    global old_tx_bias
    tx_bias = ddm_dict["tx_bias_ma"] + "mA "
    if tx_bias == old_tx_bias:
        pass
    else:
        tft.text(font, tx_bias[:4] , x, y, tx_bias_text_colour)
        old_tx_bias = tx_bias
def draw_rx_mw_value(x, y): #Draw the rx_mw value on the screen with the corroect data only if it has changed
    global old_rx_mw
    rx_mw = str(round(ddm_dict["rx_power_mw"], 2)) + " "
    if rx_mw == old_rx_mw:
        pass
    else:
        tft.text(font, "RX-mW " + rx_mw, x, y, rx_text_colour)
        old_rx_mw = rx_mw

def rx_power_bar(x, y, width, height, dBm): #calculate the rx bar and send as a bitmap for speed
    if dBm > 0:
        dBm = 0

    bar_fill_amount = round(float(dBm + 40) / 40 * (width)) #math to convert sfp dbm amount to the scale of the bar 
    
    
    color_part = GRADIENT_ROW_BYTES[:bar_fill_amount * 2] #times 2 because each pixel is represented as 2 bytes
    black_part = BLACK_PIXEL_BYTES * (width - bar_fill_amount)
    single_row = BLACK_PIXEL_BYTES + color_part + black_part
    full_buffer = single_row * height
    #plus one and minus one are to allow for the 1 black pixel to make the scrolling work correctly
    blit_buffer_split(full_buffer, x - 1, y, width + 1, height, NON_SCROLLING_WIDTH_ON_LEFT)

## Device Modes/Pages ##

def sfp_read_error_mode():
    global scroll_pos
    error_wait_time = 5
    error_flash = 0
    tft.fill(0)
    tft.text(small_font, f"ESP32 Temp : {esp32.mcu_temperature()}c", 107, 15, st7789.WHITE)

    tft.text(small_font, "Programmed By, Liam Fitzpatrick", 40, 115, st7789.WHITE)
    tft.text(small_font, "Idea, Concept & 3D print,", 60, 128, st7789.WHITE)
    tft.text(small_font, "Ash McKenzie", 107, 138, st7789.WHITE)
    tft.text(small_font, "V1.1 - Aug 20 2026", 80, 153, st7789.WHITE)

    while True:
        try:
            try:
                update_ddm_dict()
                error_wait_time -= 1
                if error_wait_time <= 0:
                    scroll_pos = 15 #this is just to trigger the main loop to execute tft.fill(0) instead of tft.fill_rect()
                    break
            except:
                pass
            try:
                update_eeprom_dict()
                error_wait_time -= 1
                if error_wait_time <= 0:
                    scroll_pos = 15 #this is just to trigger the main loop to execute tft.fill(0) instead of tft.fill_rect()
                    break
            except:
                raise Exception
                
        except:
            error_flash += 1
            time.sleep(0.1)
            if error_flash % 10 == 0:
                tft.text(font, "                 ", 25, 58, st7789.WHITE)
                time.sleep(0.2)
            else:
                tft.text(font, "Error Reading SFP", 25, 58, st7789.WHITE)
            if error_flash >= 100:
                error_flash = 0

def main_display():
    
    draw_tx_dbm_value(267, 30)
    draw_temp_c_value(265, 58)
    draw_vcc_value(250, 86)
    draw_tx_bias_value(250, 114)
    draw_rx_mw_value(155, 142)
    rx_power_bar(50, 34, RX_BAR_WIDTH, 25, ddm_dict["tx_power_db_raw"])
def main_display_init():
    tft.text(font, "TX", 10, 31, st7789.WHITE)

    try: 
        tft.text(font, eeprom_dict["ethernet_compliance_code"], 10, 59, st7789.WHITE)
    except: #if no ethernet compliance code has been found print the vender part number instead 
        tft.text(font, eeprom_dict["vender_part_num"], 10, 59, st7789.WHITE)


    tft.text(font, str(eeprom_dict["sfp_wavelengh"]) + "NM", 10, 86, st7789.WHITE)

    #Descion tree/order to display rated distance of the sfp
    distance_x = 10
    distance_y = 113
    if eeprom_dict["lengh_smf_1km"] != 0: 
        tft.text(font, str(eeprom_dict["lengh_smf_1km"]) + "KM", distance_x, distance_y, st7789.WHITE)
    elif eeprom_dict["lengh_smf_0.1km"] != 0:
        tft.text(font, str(eeprom_dict["lengh_smf_0.1km"] * 0.1) + "KM", distance_x, distance_y, st7789.WHITE)
    elif eeprom_dict["lengh_om4_10m"] != 0:
        tft.text(font, str(eeprom_dict["lengh_om4_10m"] * 10) + "m", distance_x, distance_y, st7789.WHITE)
    elif eeprom_dict["lengh_om3_10m"] != 0:
        tft.text(font, str(eeprom_dict["lengh_om3_10m"] * 10) + "m", distance_x, distance_y, st7789.WHITE)
    elif eeprom_dict["lengh_om2_10m"] != 0:
        tft.text(font, str(eeprom_dict["lengh_om2_10m"] * 10) + "m", distance_x, distance_y, st7789.WHITE)
    elif eeprom_dict["lengh_om1_10m"] != 0:
        tft.text(font, str(eeprom_dict["lengh_om1_10m"] * 10) + "m", distance_x, distance_y, st7789.WHITE)
    else:
        tft.text(font, "ERR", distance_x, distance_y, st7789.WHITE)

    tft.text(font, eeprom_dict["vender"], 11, 142, st7789.WHITE)

def alarm_and_warning_display_init():

    update_alarm_dict()

    tft.text(font, str(alarm_thres_dict["rx_pwr_high_alarm_thres"]), 2, 60, TEXT_COLOUR_RED, 00000)
    tft.text(font, str(alarm_thres_dict["rx_pwr_high_warn_thres"]), 2, 89, TEXT_COLOUR_YELLOW, 00000)
    tft.text(font, str(alarm_thres_dict["rx_pwr_low_warn_thres"]), 2, 117, TEXT_COLOUR_YELLOW, 00000)
    tft.text(font, str(alarm_thres_dict["rx_pwr_low_alarm_thres"]), 2, 146, TEXT_COLOUR_RED, 00000)

    tft.text(font, str(alarm_thres_dict["tx_pwr_high_alarm_thres"]), 55, 60, TEXT_COLOUR_RED, 00000)
    tft.text(font, str(alarm_thres_dict["tx_pwr_high_warn_thres"]), 55, 89, TEXT_COLOUR_YELLOW, 00000)
    tft.text(font, str(alarm_thres_dict["tx_pwr_low_warn_thres"]), 55, 117, TEXT_COLOUR_YELLOW, 00000)
    tft.text(font, str(alarm_thres_dict["tx_pwr_low_alarm_thres"]), 55, 146, TEXT_COLOUR_RED, 00000)

    tft.text(font, str(round(alarm_thres_dict["temp_high_alarm_thres"])) + "c", 110, 60, TEXT_COLOUR_RED, 00000)
    tft.text(font, str(round(alarm_thres_dict["temp_high_warn_thres"])) + "c", 110, 89, TEXT_COLOUR_YELLOW, 00000)
    tft.text(font, str(round(alarm_thres_dict["temp_low_warn_thres"])) + "c", 110, 117, TEXT_COLOUR_YELLOW, 00000)

    text = str(round(alarm_thres_dict["temp_low_alarm_thres"])) + "c" # change x cord to accomidate extra long values. eg -10c vs 0c
    if len(text) >= 4:
        x_cord = 107
    else:
        x_cord = 110
    tft.text(font, text, x_cord, 146, TEXT_COLOUR_RED, 00000)

    tft.text(font, str(round(alarm_thres_dict["vcc_high_alarm_thres"], 1)) + "V", 177, 60, TEXT_COLOUR_RED, 00000)
    tft.text(font, str(round(alarm_thres_dict["vcc_high_warn_thres"], 1)) + "V", 177, 89, TEXT_COLOUR_YELLOW, 00000)
    tft.text(font, str(round(alarm_thres_dict["vcc_low_warn_thres"], 1)) + "V", 177, 117, TEXT_COLOUR_YELLOW, 00000)
    tft.text(font, str(round(alarm_thres_dict["vcc_low_alarm_thres"], 1)) + "V", 177, 146, TEXT_COLOUR_RED, 00000)

    tft.text(font, str(round(alarm_thres_dict["tx_bias_high_alarm_thres"])) + "mA", 255, 60, TEXT_COLOUR_RED, 00000)
    tft.text(font, str(round(alarm_thres_dict["tx_bias_high_warn_thres"])) + "mA", 255, 89, TEXT_COLOUR_YELLOW, 00000)
    tft.text(font, str(round(alarm_thres_dict["tx_bias_low_warn_thres"])) + "mA", 255, 117, TEXT_COLOUR_YELLOW, 00000)
    tft.text(font, str(round(alarm_thres_dict["tx_bias_low_alarm_thres"])) + "mA", 255, 146, TEXT_COLOUR_RED, 00000)
    

    tft.hline(0, 61, 350, st7789.WHITE)
    tft.hline(0, 90, 350, st7789.WHITE)
    tft.hline(0, 118, 350, st7789.WHITE)
    tft.hline(0, 146, 350, st7789.WHITE)


    tft.vline(54, 62, 250, st7789.WHITE)
    tft.vline(104, 62, 250, st7789.WHITE)
    tft.vline(170, 62, 250, st7789.WHITE)
    tft.vline(248, 62, 250, st7789.WHITE)    
def alarm_and_warning_display():

    draw_rx_dbm_value2(2, 29)
    draw_tx_dbm_value(60, 29)
    draw_temp_c_value(109, 29)
    draw_vcc_value(177, 29)
    draw_tx_bias_value(255, 29)

def sfp_eeprom_data_init():
    tft.text(font, "P/N: " + eeprom_dict["vender_part_num"], 10, 31, st7789.WHITE)
    tft.text(font, "S/N: " + eeprom_dict["vender_serial_num"], 10, 59, st7789.WHITE)
    tft.text(font, "Rev. " + eeprom_dict["vender_revision_num"], 10, 86, st7789.WHITE)
    tft.text(small_font, "Listed Compliance Codes:", 10, 115, st7789.WHITE)
    starting_x = 10
    starting_y = 125
    skip = False

    for current_value, index in enumerate(active_sfp_compliance_codes):
        try:
            if skip == True:
                skip = False
            else:
                tft.text(small_font, index + " ", starting_x, starting_y, st7789.WHITE)
                if len(index) + len(active_sfp_compliance_codes[current_value + 1]) <= 36:
                    offset_x = starting_x + (len(index) * 8)
                    tft.text(small_font, ", " + active_sfp_compliance_codes[current_value + 1], offset_x, starting_y, st7789.WHITE)
                    skip = True
                else:
                    pass
                starting_y += 10
        except IndexError:
            break
def sfp_eeprom_data():
    pass

def sfp_eeprom_and_no_ddm_init():
    update_eeprom_dict()

    tft.text(font, "NO DDM SUPPORT", 45, 0, st7789.WHITE)


    tft.text(font, "Vender:" + eeprom_dict["vender"], 10, 28, st7789.WHITE)
    tft.text(font, "P/N:" + eeprom_dict["vender_part_num"], 10, 55, st7789.WHITE)
    tft.text(font, "S/N: " + eeprom_dict["vender_serial_num"], 10, 82, st7789.WHITE)
    
    #Descion tree/order to display rated distance of the sfp
    if eeprom_dict["lengh_smf_1km"] != 0: 
        distance = str(eeprom_dict["lengh_smf_1km"]) + "KM"
    elif eeprom_dict["lengh_smf_0.1km"] != 0:
        distance = str(eeprom_dict["lengh_smf_0.1km"] * 0.1) + "KM"
    elif eeprom_dict["lengh_om4_10m"] != 0:
        distance = str(eeprom_dict["lengh_om4_10m"] * 10) + "m"
    elif eeprom_dict["lengh_om3_10m"] != 0:
        distance = str(eeprom_dict["lengh_om3_10m"] * 10) + "m"
    elif eeprom_dict["lengh_om2_10m"] != 0:
        distance = str(eeprom_dict["lengh_om2_10m"] * 10) + "m"
    elif eeprom_dict["lengh_om1_10m"] != 0:
        distance = str(eeprom_dict["lengh_om1_10m"] * 10) + "m"
    else:
        distance = "ERR"

    tft.text(font, str(eeprom_dict["sfp_wavelengh"]) + "NM  " + distance, 10, 108, st7789.WHITE)

    tft.text(small_font, "Listed Compliance Codes:", 10, 138, st7789.WHITE)
    starting_x = 10
    starting_y = 148
    skip = False

    for current_value, index in enumerate(active_sfp_compliance_codes):
        try:
            if skip == True:
                skip = False
            else:
                tft.text(small_font, index + " ", starting_x, starting_y, st7789.WHITE)
                if len(index) + len(active_sfp_compliance_codes[current_value + 1]) <= 36:
                    offset_x = starting_x + (len(index) * 8)
                    tft.text(small_font, ", " + active_sfp_compliance_codes[current_value + 1], offset_x, starting_y, st7789.WHITE)
                    skip = True
                else:
                    pass
                starting_y += 10
        except IndexError:
            break
def sfp_eeprom_and_no_ddm():
    pass



def graph_line(x0, y0, x1, y1):



    steep = abs(y1 - y0) > abs(x1 - x0)
    if steep:
        x0, y0 = y0, x0
        x1, y1 = y1, x1
    if x0 > x1:
        x0, x1 = x1, x0
        y0, y1 = y1, y0
    dx = x1 - x0
    dy = abs(y1 - y0)
    err = dx // 2
    ystep = 1 if y0 < y1 else -1
    while x0 <= x1:
        if steep:
            graph_pixel(y0, x0)
        else:
            graph_pixel(x0, y0)

        err -= dy
        if err < 0:
            y0 += ystep
            err += dx
        x0 += 1


def graph_pixel(x, y):
    global black_thres_upper

    global red_thres_upper
    global yellow_thres_upper

    global yellow_thres_lower
    global red_thres_lower

    global black_thres_lower


    if y >= red_thres_lower or y <= red_thres_upper:
        pixel_colour = TEXT_COLOUR_RED
    elif y >= yellow_thres_lower or y <= yellow_thres_upper:
        pixel_colour = TEXT_COLOUR_YELLOW
    else:
        pixel_colour = TEXT_COLOUR_WHITE



    if y <= black_thres_upper:
        y = black_thres_upper
    elif y >= black_thres_lower:
        return

    tft.pixel(x, y, pixel_colour)

START_Y = 34
HEIGHT = 126
START_X = 15
WIDTH = 300
NON_SCROLLING_WIDTH_ON_LEFT = START_X
HIGH_SCALE = 0
LOW_SCALE = -30
scroll_pos = START_X
graph_time_label = "<-- 5 MIN -->"
tft.vscrdef(START_X, 320 - START_X, 0) #setup scrolling params
old_pixel_x = 0
old_pixel_y = 0
yellow_thres_lower = 0
red_thres_lower = 0
yellow_thres_upper = 0
red_thres_upper = 0
black_thres_lower = 0
black_thres_upper = 0
graph_black_buffer = struct.pack(">H", 0) * HEIGHT
draw_first_line_from_bottom = False
def graph_5_min_init():

    global old_pixel_x
    global old_pixel_y
    global yellow_thres_lower
    global red_thres_lower
    global black_thres_upper
    global black_thres_lower
    global yellow_thres_upper
    global red_thres_upper

    
    tft.text(small_font,"0", START_X - 12, START_Y - 4, TEXT_COLOUR_WHITE)
    tft.line(START_X - 1, START_Y, START_X - 1, START_Y + HEIGHT, TEXT_COLOUR_WHITE) #Vertial line of the left of the graph
    tft.line(START_X - 1, START_Y + HEIGHT, START_X + WIDTH, START_Y + HEIGHT, TEXT_COLOUR_WHITE)#horizontal line of the bottom

    graph_5_min()

    update_ddm_dict()
    update_alarm_dict()

    yellow_thres_upper = map_range(alarm_thres_dict["rx_pwr_high_warn_thres"], LOW_SCALE, HIGH_SCALE, START_Y+HEIGHT, START_Y)
    red_thres_upper = map_range(alarm_thres_dict["rx_pwr_high_alarm_thres"], LOW_SCALE, HIGH_SCALE, START_Y+HEIGHT, START_Y)
    yellow_thres_lower = map_range(alarm_thres_dict["rx_pwr_low_warn_thres"], LOW_SCALE, HIGH_SCALE, START_Y+HEIGHT, START_Y)
    red_thres_lower = map_range(alarm_thres_dict["rx_pwr_low_alarm_thres"], LOW_SCALE, HIGH_SCALE, START_Y+HEIGHT, START_Y)
    black_thres_lower = START_Y + HEIGHT - 1
    black_thres_upper = START_Y

    print(f"Yellow Y Value Thres {yellow_thres_lower} |RED Y Value Thres: {red_thres_lower} | Black Y Value Thres {black_thres_lower}")

    rx_data_list = rx_value_list

    if rx_data_list == None: #Catch for if the device is booted in graph mode and has no sd card in it 
        print("Not enough data stored yet, not drawing graph")
        return

    
    if len(rx_data_list) >= WIDTH:
        items_over_300 = len(rx_data_list) - GRAPH_AND_DATA_STORAGE_WINDOW
        print(f"{items_over_300} = {len(rx_data_list)} -{ GRAPH_AND_DATA_STORAGE_WINDOW}")
        print(f"rx_data_list[0:{items_over_300}]")
        del rx_data_list[0:items_over_300]
    else:
        print("Not enough data stored yet, not drawing graph")
        print(f"DATA LIST LENGH{len(rx_data_list)}")
        return
    print(f"DATA LIST LENGH{len(rx_data_list)}")


    old_pixel_x = START_X + 1
    old_pixel_y = map_range(float(rx_data_list[0]), LOW_SCALE, HIGH_SCALE, START_Y+HEIGHT, START_Y)
    
    time_b4_graph = time.ticks_ms() / 1000
    print(f"Starting list generation @ {time_b4_graph}")
    
    for x in range(WIDTH): #main drawing graph loop

        y = map_range(rx_data_list[x], LOW_SCALE, HIGH_SCALE, START_Y+HEIGHT, START_Y)
        
        x_plus_start = x + START_X + 1
    
        graph_line(old_pixel_x, old_pixel_y, x_plus_start, y)

        #print(f"Printing LINE | X0: {x_plus_start} Y0: {y} --- X1: {old_pixel_x} Y1: {old_pixel_y} | Current value: {rx_data_list[x]}")
        
        old_pixel_x = x_plus_start
        old_pixel_y = y

        

    time_after_graph = time.ticks_ms() / 1000
    print(f'Graph generation took {time_after_graph - time_b4_graph}')
def graph_5_min():
    global scroll_pos
    global old_rx_pwr
    global old_pixel_x
    global old_pixel_y
    global draw_first_line_from_bottom

    draw_rx_dbm_value(267 + scroll_pos, 0, True)

    text(small_font, graph_time_label, 113 + scroll_pos, 164, TEXT_COLOUR_WHITE)
    text(small_font, "-30", scroll_pos + 15, 164, TEXT_COLOUR_RED)
    text(small_font," NOW", 272 + scroll_pos, START_Y + HEIGHT + 4, TEXT_COLOUR_WHITE)
    text(font, "RX", 13 + scroll_pos, 0, st7789.WHITE)

    if draw_first_line_from_bottom == True:
        draw_first_line_from_bottom = False
        y = map_range(-40, LOW_SCALE, HIGH_SCALE, START_Y+HEIGHT, START_Y)
    else:
        y = map_range(round(ddm_dict["rx_power_db_raw"], 1), LOW_SCALE, HIGH_SCALE, START_Y+HEIGHT, START_Y)
    x_plus_start = scroll_pos + START_X
    if abs(x_plus_start - old_pixel_x) <= 2: #prevent lines going across the screen when the scroll pos resets and when the first "realtime" line is drawn
        tft.blit_buffer(graph_black_buffer, x_plus_start, START_Y, 1, HEIGHT)
        graph_line(old_pixel_x, old_pixel_y, x_plus_start, y)
        #print(f"Printing LINE | X0: {x_plus_start} Y0: {y} | X1: {old_pixel_x} Y1: {old_pixel_y} | Current value: {ddm_dict["rx_power_db_raw"]}")
    else:
        tft.blit_buffer(graph_black_buffer, x_plus_start, START_Y, 1, HEIGHT)
    old_pixel_x = x_plus_start
    old_pixel_y = y

    tft.vscsad(scroll_pos + 15)
    scroll_pos = scroll_pos + 1
    if scroll_pos == 305:
        scroll_pos = 0


display_mode = 1
# 1 = Main Display
# 2 = Graph Screen Showing the last 5 minutes 
# 3 = Display the alarm and warning thresholds for each ddm data point
# 4 = Additional sfp/eeprom data such as part number, etc
# 11 = No DDM but sfp does has eeprom data

#define this for tracking how often to save & read the data form the sd card to be able to draw graph and add new values
seconds_since_last_save = 0
rx_value_list = read_rx_data_from_sd_card()

while True:

    if scroll_pos == 0:
        tft.fill_rect(0, 32, 320, 140, 0)
    else:
        tft.fill(0)
    #reset graph scroll pos
    scroll_pos = 0
    tft.vscsad(15)

    #Clear any old sfp data
    ddm_dict.clear()
    ddm_alarm_dict.clear()
    eeprom_dict.clear()

    #reset the touch screen
    touch_press_timer = 0

    try:
        try:
            update_ddm_dict()
            no_ddm = False
            if display_mode >= 10:
                display_mode = 1
        except:
            update_eeprom_dict()
            no_ddm = True
            display_mode = 11
    except OSError as e: #If not sfp detected enter a loop to display the error
        print("Error Reading SFP", e)
        sfp_read_error_mode()
        continue

    cycles = 0 #temp var to benchmark cpu cycles for optimisation

    if no_ddm == True: #Main loop for sfps that support no DDM
        if display_mode == 11:
            sfp_eeprom_and_no_ddm_init()
        while True:
            try:
                update_eeprom_dict(print_data=False)
            except OSError as e: #If not sfp detected enter a loop to display the error
                print("Error Reading SFP", e)
                break
            if display_mode == 11:
                sfp_eeprom_and_no_ddm()
            
    else: #Main display and DDM data update loop for a sfp that supports ddm

        #update these to force a redraw of these values since the screens been cleared 
        old_rx_pwr = old_rx_pwr2 = old_tx_pwr = old_temp_c = old_tx_bias = old_vcc = old_rx_mw = None 
        

        update_eeprom_dict()
        tft.text(font, "RX", 13, 0, st7789.WHITE)
        if display_mode == 1:
            main_display_init()
        elif display_mode == 2:
            graph_5_min_init()
        elif display_mode == 3:
            sfp_eeprom_data_init()
        elif display_mode == 4:
            alarm_and_warning_display_init()


        while True: 

            try:
                update_ddm_dict()
            except OSError as e: #If not sfp detected enter a loop to display the error
                print("Error Reading SFP", e)
                break
        
            search_for_alarms()


            #Touch Screen Logic 
            touchscreen_press_state = touchScreen.is_pressed()
            if not lock_touch:
                if touch_press_timer >= 80:
                    lock_touch = True
                    touch_press_timer = 0
                    if display_mode == 2:
                        print("Long touch press detected on graph display mode, erasing data")
                        blank_list = [-40]
                        write_rx_data_to_sd_card(blank_list, True)
                        draw_first_line_from_bottom = True
                        rx_value_list = []
                        break 
                elif touchscreen_press_state:
                    touch_press_timer += 1
                elif 1 <= touch_press_timer < 80:
                    touch_press_timer = 0
                    display_mode = display_mode + 1
                    if display_mode >= 5:
                        display_mode = 1
                    print("Short touch press detected, changing pages")
                    break
            elif not touchscreen_press_state:
                lock_touch = False
                touch_press_timer = 0


            rx_power_bar(50 + scroll_pos, 3, RX_BAR_WIDTH, 25, ddm_dict["rx_power_db_raw"])

            draw_rx_dbm_value(267 + scroll_pos, 0)

            if display_mode == 1:
                main_display()
            elif display_mode == 3:
                sfp_eeprom_data()
            elif display_mode == 4:
                alarm_and_warning_display()

            cycles = cycles + 1

            current_time_rounded = round(time.ticks_ms() / 1000)
            if current_time_rounded > old_time: # if one second has passed 

                old_time = current_time_rounded
                print(f"Old Time: {old_time} | Current Time: {time.ticks_ms() / 1000} (rounded: {current_time_rounded}) | Cycles Per Second: {cycles}")
                cycles = 0

                if display_mode == 2:
                    graph_5_min()         

                if DISABLE_RX_LOGGING == False: 
                    rx_value_list.append(round(ddm_dict["rx_power_db_raw"], 1))
                    seconds_since_last_save = seconds_since_last_save + 1
                    if seconds_since_last_save >= 10:
                        seconds_since_last_save = 0 
                        if len(rx_value_list) >= GRAPH_AND_DATA_STORAGE_WINDOW:
                            items_over_300 = len(rx_value_list) - GRAPH_AND_DATA_STORAGE_WINDOW 
                            print(f"Lengh of rx_value_list is: {len(rx_value_list)} Deleting first {items_over_300} entries entries & savingn data to SD card")
                            del rx_value_list[0:items_over_300]
                            write_rx_data_to_sd_card(rx_value_list, True)
                            #print(rx_value_list)
                            print(f"Lengh of rx_value_list is now: {len(rx_value_list)}")
                        else:
                            print(f"Lengh of rx_value_list is: {len(rx_value_list)} NOT Deleting old entries & filling start of the list with blank values then saving")
                            for i in range(GRAPH_AND_DATA_STORAGE_WINDOW - len(rx_value_list)):
                                rx_value_list.insert(0, -40)
                            write_rx_data_to_sd_card(rx_value_list, True)
                            
