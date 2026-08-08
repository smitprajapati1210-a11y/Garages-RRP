import sys
import time
import math
import serial.tools.list_ports
from pynput import keyboard

try:
    from python_st3215 import ST3215, ServoNotRespondingError
except ImportError:
    try:
        from st3215 import ST3215
        ServoNotRespondingError = Exception
    except ImportError:
        print("Please install the python-st3215 library first: pip install python-st3215 --break-system-packages")
        sys.exit(1)

# ==========================================
# CONFIGURATION
# ==========================================
SPEED_MOVE = 1000      # Speed when moving
INVERT_LEFT = False    # Match control.py
INVERT_RIGHT = True    # Match control.py

WHEEL_DIAMETER_MM = 65 # From requirements
DISTANCE_CM = 10       # From requirements
TICKS_PER_REVOLUTION = 4096

# Calculate target ticks
circumference_mm = WHEEL_DIAMETER_MM * math.pi
distance_mm = DISTANCE_CM * 10
target_ticks = int((distance_mm / circumference_mm) * TICKS_PER_REVOLUTION)
# ==========================================

current_keys = set()
running = True
move_trigger = False
is_moving = False

def on_press(key):
    global move_trigger, is_moving
    try:
        if hasattr(key, 'char') and key.char:
            char = key.char.lower()
            if char == 'w' and not is_moving and char not in current_keys:
                move_trigger = True
            current_keys.add(char)
    except AttributeError:
        pass

def on_release(key):
    global running
    try:
        if hasattr(key, 'char') and key.char:
            char = key.char.lower()
            current_keys.discard(char)
            if char == 'q':
                running = False
                return False
    except AttributeError:
        pass
    
    if key == keyboard.Key.esc:
        running = False
        return False

def find_servo_port():
    ports = list(serial.tools.list_ports.comports())
    if not ports: return None
    usb_ports = [p.device for p in ports if "USB" in p.description.upper() or "usb" in p.device.lower()]
    return usb_ports[0] if usb_ports else ports[0].device

def scan_for_servo_ids(controller):
    print("\nScanning daisy chain for connected servos (checking IDs 1 to 30)...")
    found_ids = []
    for test_id in range(1, 31):
        try:
            if hasattr(controller, 'wrap_servo'):
                servo = controller.wrap_servo(test_id)
                servo.sram.read_current_location()
                found_ids.append(test_id)
                print(f"--> Found servo with ID: {test_id}!")
        except:
            pass
    return found_ids

def set_wheel_mode(controller, servos, servo_id):
    try:
        if servos and servo_id in servos:
            servo = servos[servo_id]
            if hasattr(servo, 'eeprom') and hasattr(servo.eeprom, 'write_operating_mode'):
                if hasattr(servo.eeprom, 'unlock'): servo.eeprom.unlock()
                servo.eeprom.write_operating_mode(1)
                if hasattr(servo.eeprom, 'lock'): servo.eeprom.lock()
            elif hasattr(servo, 'set_mode'):
                servo.set_mode(1)
    except:
        pass

def set_motor_speed(controller, servos, servo_id, speed):
    try:
        if servos and servo_id in servos:
            servo = servos[servo_id]
            if hasattr(servo.sram, 'write_running_speed'): servo.sram.write_running_speed(speed)
            elif hasattr(servo.sram, 'write_target_velocity'): servo.sram.write_target_velocity(speed)
            elif hasattr(servo.sram, 'write_target_speed'): servo.sram.write_target_speed(speed)
            elif hasattr(servo, 'write_speed'): servo.write_speed(speed)
            elif hasattr(controller, 'WriteSpeed'): controller.WriteSpeed(servo_id, speed)
        elif hasattr(controller, 'WriteSpeed'):
            controller.WriteSpeed(servo_id, speed)
    except:
        pass

def get_motor_position(controller, servos, servo_id):
    try:
        if servos and servo_id in servos:
            servo = servos[servo_id]
            if hasattr(servo.sram, 'read_current_location'): return servo.sram.read_current_location()
            elif hasattr(controller, 'ReadPos'): return controller.ReadPos(servo_id)
        elif hasattr(controller, 'ReadPos'):
            return controller.ReadPos(servo_id)
    except:
        pass
    return "ERR"

def main():
    global move_trigger, running, is_moving
    print("Looking for Servo Driver Board...")
    port_name = find_servo_port()
    
    if not port_name:
        print("Error: No serial ports found.")
        sys.exit(1)
        
    print(f"Connecting to port: {port_name} (Baudrate: 1,000,000)")
    
    try:
        controller = ST3215(port_name)
        found_ids = scan_for_servo_ids(controller)
        
        if not found_ids:
            print("\nCould not find any servos.")
            return
            
        print(f"\nSuccessfully found {len(found_ids)} motor(s) with IDs: {found_ids}")
        
        if len(found_ids) >= 2:
            LEFT_FRONT_ID = found_ids[0]
            RIGHT_BACK_ID = found_ids[1]
            print(f"Assigning Left-Front to ID {LEFT_FRONT_ID} and Right-Back to ID {RIGHT_BACK_ID}.")
        elif len(found_ids) == 1:
            print("Only 1 motor found. Assigning it to both Left and Right for testing...")
            LEFT_FRONT_ID = found_ids[0]
            RIGHT_BACK_ID = found_ids[0]
        else:
            return

        servos = {}
        if hasattr(controller, 'wrap_servo'):
            try:
                servos[LEFT_FRONT_ID] = controller.wrap_servo(LEFT_FRONT_ID)
                servos[RIGHT_BACK_ID] = controller.wrap_servo(RIGHT_BACK_ID)
            except Exception as e:
                pass

        for sid in [LEFT_FRONT_ID, RIGHT_BACK_ID]:
            set_wheel_mode(controller, servos, sid)
            if sid in servos and hasattr(servos[sid].sram, 'torque_enable'):
                try: servos[sid].sram.torque_enable()
                except: pass
        
        set_motor_speed(controller, servos, LEFT_FRONT_ID, 0)
        set_motor_speed(controller, servos, RIGHT_BACK_ID, 0)

        print("\n=====================================================")
        print(f" Robot {DISTANCE_CM}cm Movement Script")
        print("=====================================================")
        print(f" Wheel Diameter: {WHEEL_DIAMETER_MM} mm")
        print(f" Target Distance: {DISTANCE_CM} cm ({target_ticks} ticks)")
        print("=====================================================")
        print(" Controls:")
        print("   W : Move Forward 10 cm")
        print("   Q or ESC : Quit")
        print("=====================================================")

        listener = keyboard.Listener(on_press=on_press, on_release=on_release)
        listener.start()

        while running:
            lf_pos = get_motor_position(controller, servos, LEFT_FRONT_ID)
            rb_pos = get_motor_position(controller, servos, RIGHT_BACK_ID)
            
            if move_trigger:
                is_moving = True
                move_trigger = False
                print(f"\nMoving forward {DISTANCE_CM} cm...")
                
                lf_accumulated = 0
                rb_accumulated = 0
                
                prev_lf_pos = get_motor_position(controller, servos, LEFT_FRONT_ID)
                prev_rb_pos = get_motor_position(controller, servos, RIGHT_BACK_ID)
                
                # Start motors
                final_lf = SPEED_MOVE if not INVERT_LEFT else -SPEED_MOVE
                final_rb = SPEED_MOVE if not INVERT_RIGHT else -SPEED_MOVE
                
                set_motor_speed(controller, servos, LEFT_FRONT_ID, final_lf)
                set_motor_speed(controller, servos, RIGHT_BACK_ID, final_rb)
                
                moving_active = True
                while moving_active and running:
                    curr_lf_pos = get_motor_position(controller, servos, LEFT_FRONT_ID)
                    curr_rb_pos = get_motor_position(controller, servos, RIGHT_BACK_ID)
                    
                    if isinstance(curr_lf_pos, int) and isinstance(prev_lf_pos, int):
                        diff_lf = curr_lf_pos - prev_lf_pos
                        # Handle 4096-tick wraparound
                        if diff_lf > 2048: diff_lf -= 4096
                        elif diff_lf < -2048: diff_lf += 4096
                        lf_accumulated += abs(diff_lf)
                        prev_lf_pos = curr_lf_pos
                        
                    if isinstance(curr_rb_pos, int) and isinstance(prev_rb_pos, int):
                        diff_rb = curr_rb_pos - prev_rb_pos
                        # Handle 4096-tick wraparound
                        if diff_rb > 2048: diff_rb -= 4096
                        elif diff_rb < -2048: diff_rb += 4096
                        rb_accumulated += abs(diff_rb)
                        prev_rb_pos = curr_rb_pos
                    
                    lf_str = str(curr_lf_pos) if curr_lf_pos != "ERR" else "ERR"
                    rb_str = str(curr_rb_pos) if curr_rb_pos != "ERR" else "ERR"
                    
                    print(f"Live Pos -> LF: {lf_str}, RB: {rb_str} | Dist -> LF: {lf_accumulated}/{target_ticks}, RB: {rb_accumulated}/{target_ticks}     ", end="\r")
                    
                    avg_dist = (lf_accumulated + rb_accumulated) / 2
                    if avg_dist >= target_ticks:
                        moving_active = False
                        
                    time.sleep(0.01)
                
                # Stop motors
                set_motor_speed(controller, servos, LEFT_FRONT_ID, 0)
                set_motor_speed(controller, servos, RIGHT_BACK_ID, 0)
                print("\nMovement complete. Ready for next command.")
                is_moving = False
                
            else:
                print(f"Status: Idle | Pos: [LF: {lf_pos}, RB: {rb_pos}]                    ", end="\r")
                time.sleep(0.05)
                
        print("\n\nQuitting... Stopping motors.")
        set_motor_speed(controller, servos, LEFT_FRONT_ID, 0)
        set_motor_speed(controller, servos, RIGHT_BACK_ID, 0)

    except KeyboardInterrupt:
        print("\n\nStopped by user (Ctrl+C). Exiting gracefully...")
        try:
            set_motor_speed(controller, servos, LEFT_FRONT_ID, 0)
            set_motor_speed(controller, servos, RIGHT_BACK_ID, 0)
        except:
            pass
    except Exception as e:
        print(f"\nError: {e}")
    finally:
        if 'controller' in locals() and hasattr(controller, 'close'):
            controller.close()

if __name__ == "__main__":
    main()
