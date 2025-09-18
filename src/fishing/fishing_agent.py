import cv2 as cv
import numpy as np
import pyautogui
import time
from threading import Thread
import os


class FishingAgent:
    def __init__(self, main_agent):
        self.main_agent = main_agent
        
        # interpolate here_path to get the path to the fishing target image
        here_path = os.path.dirname(os.path.realpath(__file__))
        self.fishing_target = cv.imread(
            os.path.join(
                here_path,
                "assets", "fishing_target.png"
            )
        )
        
        self.fishing_thread = None
        self.lure_accessory_timer = 0
        self.lure_accessory_duration = 600  # 10 minutes
        self.lure_accessory_cast_duration = 5  # 5 seconds
        self.open_clams_timer = time.time()
        self.fishing_timeout = 20  # seconds

    def cast_lure(self):
        print("Casting!...")
        self.fishing = True
        self.cast_time = time.time()
        pyautogui.press('1')
        # Random delay to find the lure
        time.sleep(self.get_random_sleep_time_in_ms(750, 3000))
        self.find_lure()

    def find_lure(self, threshold=0.725, max_attempts=10):
        """
        Busca el señuelo en la pantalla iterativamente hasta que el valor de coincidencia
        sea mayor o igual al umbral (threshold) o se alcance el número máximo de intentos.
        
        :param threshold: Valor mínimo de coincidencia aceptable (0.0 a 1.0).
        :param max_attempts: Número máximo de intentos para encontrar el señuelo.
        """
        attempts = 0
        while attempts < max_attempts:
            # Realizar la coincidencia de plantillas
            lure_location = cv.matchTemplate(self.main_agent.cur_img, self.fishing_target, cv.TM_CCOEFF_NORMED)
            min_val, max_val, min_loc, max_loc = cv.minMaxLoc(lure_location)

            print(f"Attempt {attempts + 1}: Max correlation = {max_val}")  # Depuración

            # Verificar si el valor de coincidencia supera el umbral
            if max_val >= threshold:
                print("Lure found!")
                self.lure_location = max_loc
                self.move_to_lure()
                return  # Salir de la función si se encuentra el señuelo

            # Incrementar el contador de intentos
            attempts += 1
            time.sleep(0.1)  # Esperar un poco antes de intentar nuevamente

        # Si no se encuentra el señuelo después de los intentos, manejar el caso
        print(f"Failed to find lure after {max_attempts} attempts.")
        self.cast_lure()

    def move_to_lure(self):
        if self.lure_location:
            # print lure location
            print("Moving to lure location: " + str(self.lure_location))
            pyautogui.moveTo(self.lure_location[0] + 32, self.lure_location[1] + 5, .45, pyautogui.easeOutQuad)
            self.watch_lure()
        else:
            print("Warning: Attempted to move to lure_location, but lure_location is None (fishing_agent.py line 32)")
            return False

    def watch_lure(self):
        time_start = time.time()
        last_log_time = int(time.time())
        print("Watching lure...")
        
        while True:
            pixel_color = self.main_agent.cur_imgHSV[self.lure_location[1] + 5][self.lure_location[0] + 32]
        
            if (time.time() - time_start >= self.fishing_timeout):
                print("Fishing timeout!")
                break
            
            # Print pixel_color and lure location every 0.5 seconds
            if (time.time() - last_log_time >= 0.5): 
                print("Pixel_color HSL: " + str(pixel_color))
                last_log_time = time.time()

            # if self.main_agent.zone == "Dustwallow":
            #     #print("Dustwallow day")
            #     if pixel_color[0] >= 20 or pixel_color[1] < 60 or pixel_color[2] < 40:
            #         print("Bite detected!")
            #         break
            # elif self.main_agent.zone == "Feralas" and self.main_agent.time == "night":
            #     #print("Feralas night")
            #     if pixel_color[0] >= 70:
            #         print("Bite detected!")
            #         break
     
            if self.main_agent.zone == "Tanaris":
                if pixel_color[1] < 0 or pixel_color[2] > 200:
                    print("Bite detected!")
                    break
            if self.main_agent.zone == "Hinterlands":
                if pixel_color[1] < 90 or pixel_color[2] > 180:
                    print("Bite detected!")
                    break
            elif self.main_agent.zone == "Stormwind":
                if pixel_color[1] < 85 or pixel_color[2] > 215:
                    print("Bite detected!")
                    break
            elif self.main_agent.zone == "Azshara":
                if pixel_color[1] < 80 or pixel_color[2] > 200:
                   print("Bite detected!")
                   break
        print("Last Pixel HSL: " + str(pixel_color))
        time.sleep(self.get_random_sleep_time_in_ms(100, 800))
        self.pull_line()

    def pull_line(self):
        print("Tirando de la caña...")
        pyautogui.rightClick()
        self.run()
    
    def use_lure_accessory(self):
        # If lure accesory timer pass 10 minutes, press 2 to use lure accesory
        if (time.time() - self.lure_accessory_timer >= (self.lure_accessory_duration + self.lure_accessory_cast_duration) or self.lure_accessory_timer == 0):
            print("Using lure accesory...")
            pyautogui.press('2')
            self.lure_accessory_timer = time.time()
            # Wait 5 seconds to lure accesory casting
            time.sleep(5)
    
        # Print remaining time to use lure accesory
        remaining_time = (self.lure_accessory_duration + self.lure_accessory_cast_duration) - (time.time() - self.lure_accessory_timer)
        print("Remaining time to use lure accesory: " + str(remaining_time) + " seconds")
    
    def open_clams_from_bag(self):
        # If open clam timer pass 20 minutes, press 3 (20 times) to open clams
        if (time.time() - self.open_clams_timer >= 1200):
            print("Opening clams from bag...")
            self.open_clams_timer = time.time()
            for i in range(20):
                pyautogui.press('3')
                time.sleep(self.get_random_sleep_time_in_ms(200, 350))

         # Print remaining time to open clams
        remaining_time = (1200) - (time.time() - self.open_clams_timer)
        print("Remaining time to open clams: " + str(remaining_time) + " seconds")
       
    def run(self):
        if self.main_agent.cur_img is None:
            print("Image capture not found!  Did you start the screen capture thread?")
            return

        # Fishing delay between fish iteration
        sleep_seconds = self.get_random_sleep_time(1, 2)
        print("Starting fishing thread in " + str(sleep_seconds) + " seconds...")
        time.sleep(sleep_seconds)

        # Open clams from bag to keep space on bag
        self.open_clams_from_bag()

        # Use lure accesory
        self.use_lure_accessory()

        # Start fishing thread
        self.fishing_thread = Thread(
            target=self.cast_lure, 
            args=(),
            name="fishing thread",
            daemon=True)    
        self.fishing_thread.start()
    
    # Get random sleep seconds between min_time and max_time
    @staticmethod
    def get_random_sleep_time(min_time, max_time):
        return np.random.randint(min_time, max_time + 1)

    # Sleep milliseconds between min_time and max_time
    @staticmethod
    def get_random_sleep_time_in_ms(min_time, max_time):
        return np.random.randint(min_time, max_time) / 1000.0
