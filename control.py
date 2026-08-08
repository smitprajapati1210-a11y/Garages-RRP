import sys
import time
import serial.tools.list_ports

try:
    from pynput import keyboard
except ImportError:
    print("Please install the pynput library for hold-to-move controls: pip install pynput --break-system-packages")
    sys.exit(1)

try:
    # Attempting to import from the most common library versions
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
# Maximum speed for the motors 
SPEED_MAX = 1500

# Depending on how the motors are mounted, you might need to invert one side.
# Set to True if a motor spins backwards when it should go forward.
INVERT_LEFT = False
INVERT_RIGHT = True 
# ==========================================

# Track currently pressed keys for smooth hold-to-move
current_keys = set()
running = True

def on_press(key):
    try:
        if hasattr(key, 'char') and key.char:
            current_keys.add(key.char.lower())
    except AttributeError:
        pass

def on_release(key):
    global running
    try:
        if hasattr(key, 'char') and key.char:
            current_keys.discard(key.char.lower())
            
            if key.char.lower() == 'q':
                running = False
                return False  # Stop listener
    except AttributeError:
        pass
    
    if key == keyboard.Key.esc:
        running = False
        return False  # Stop listener

def find_servo_port():
    """Finds the serial port for the servo driver board."""
    ports = list(serial.tools.list_ports.comports())
    if not ports:
        return None
        
    usb_ports = []
    for port in ports:
        if "USB" in port.description.upper() or "usb" in port.device.lower():
            usb_ports.append(port.device)
            
    if not usb_ports:
        return ports[0].device
        
    return usb_ports[0]

def scan_for_servo_ids(controller):
    """Scans the bus for active servo IDs."""
    print("\nScanning daisy chain for connected servos (checking IDs 1 to 30)...")
    found_ids = []
    for test_id in range(1, 31):
        try:
            if hasattr(controller, 'wrap_servo'):
                servo = controller.wrap_servo(test_id)
                # Attempt to read something to test if it responds
                servo.sram.read_current_location()
                found_ids.append(test_id)
                print(f"--> Found servo with ID: {test_id}!")
        except ServoNotRespondingError:
            pass
        except Exception:
            pass
    return found_ids

def set_wheel_mode(controller, servos, servo_id):
    """Attempts to set the servo to wheel/motor mode for continuous rotation."""
    try:
        if servos and servo_id in servos:
            servo = servos[servo_id]
            if hasattr(servo, 'eeprom') and hasattr(servo.eeprom, 'write_operating_mode'):
                if hasattr(servo.eeprom, 'unlock'):
                    servo.eeprom.unlock()
                servo.eeprom.write_operating_mode(1)
                if hasattr(servo.eeprom, 'lock'):
                    servo.eeprom.lock()
            elif hasattr(servo, 'set_mode'):
                servo.set_mode(1)
    except Exception:
        pass

def set_motor_speed(controller, servos, servo_id, speed):
    """Sends a speed command to the specified motor."""
    try:
        if servos and servo_id in servos:
            servo = servos[servo_id]
            if hasattr(servo.sram, 'write_running_speed'):
                servo.sram.write_running_speed(speed)
            elif hasattr(servo.sram, 'write_target_velocity'):
                servo.sram.write_target_velocity(speed)
            elif hasattr(servo.sram, 'write_target_speed'):
                servo.sram.write_target_speed(speed)
            elif hasattr(servo, 'write_speed'):
                servo.write_speed(speed)
            else:
                if hasattr(controller, 'WriteSpeed'):
                    controller.WriteSpeed(servo_id, speed)
        else:
            if hasattr(controller, 'WriteSpeed'):
                controller.WriteSpeed(servo_id, speed)
    except Exception:
        pass

def get_motor_position(controller, servos, servo_id):
    """Reads the current position of the specified motor."""
    try:
        if servos and servo_id in servos:
            servo = servos[servo_id]
            if hasattr(servo.sram, 'read_current_location'):
                return servo.sram.read_current_location()
            elif hasattr(controller, 'ReadPos'):
                return controller.ReadPos(servo_id)
        else:
            if hasattr(controller, 'ReadPos'):
                return controller.ReadPos(servo_id)
    except Exception:
        pass
    return "ERR"

def main():
    print("Looking for Servo Driver Board...")
    port_name = find_servo_port()
    
    if not port_name:
        print("Error: No serial ports found. Please check your USB connections.")
        sys.exit(1)
        
    print(f"Connecting to port: {port_name} (Baudrate: 1,000,000)")
    
    try:
        controller = ST3215(port_name)
        
        found_ids = scan_for_servo_ids(controller)
        
        if not found_ids:
            print("\nCould not find any servos. Make sure they are powered and connected.")
            return
            
        print(f"\nSuccessfully found {len(found_ids)} motor(s) with IDs: {found_ids}")
        
        if len(found_ids) >= 2:
            LEFT_FRONT_ID = found_ids[0]
            RIGHT_BACK_ID = found_ids[1]
            print(f"Automatically assigning Left-Front to ID {LEFT_FRONT_ID} and Right-Back to ID {RIGHT_BACK_ID}.")
        elif len(found_ids) == 1:
            print("Only found 1 motor. Assigning it to both Left and Right for testing...")
            LEFT_FRONT_ID = found_ids[0]
            RIGHT_BACK_ID = found_ids[0]
        else:
            print("No motors found to control.")
            return

        servos = {}
        if hasattr(controller, 'wrap_servo'):
            try:
                servos[LEFT_FRONT_ID] = controller.wrap_servo(LEFT_FRONT_ID)
                servos[RIGHT_BACK_ID] = controller.wrap_servo(RIGHT_BACK_ID)
            except Exception as e:
                print(f"Warning: Could not wrap servos: {e}")

        # Initialize wheel mode and enable torque
        for sid in [LEFT_FRONT_ID, RIGHT_BACK_ID]:
            set_wheel_mode(controller, servos, sid)
            
            if sid in servos and hasattr(servos[sid].sram, 'torque_enable'):
                try:
                    servos[sid].sram.torque_enable()
                except:
                    pass
        
        set_motor_speed(controller, servos, LEFT_FRONT_ID, 0)
        set_motor_speed(controller, servos, RIGHT_BACK_ID, 0)

        print("\n=====================================================")
        print(" Robot HOLD-TO-MOVE Control Started")
        print("=====================================================")
        print(" Controls (Hold to move, Release to stop):")
        print("   W : Move Forward")
        print("   S : Move Backward")
        print("   A : Turn Left")
        print("   D : Turn Right")
        print("   Q or ESC : Quit")
        print("=====================================================")

        # Start listening to the keyboard
        listener = keyboard.Listener(on_press=on_press, on_release=on_release)
        listener.start()

        last_lf_speed = 0
        last_rb_speed = 0

        # Main control loop (runs ~20 times per second)
        while running:
            lf_speed = 0
            rb_speed = 0
            
            # Combine keys for smooth multi-directional control
            if 'w' in current_keys:
                lf_speed += SPEED_MAX
                rb_speed += SPEED_MAX
            if 's' in current_keys:
                lf_speed -= SPEED_MAX
                rb_speed -= SPEED_MAX
            if 'a' in current_keys:
                lf_speed += SPEED_MAX
                rb_speed -= SPEED_MAX
            if 'd' in current_keys:
                lf_speed -= SPEED_MAX
                rb_speed += SPEED_MAX

            # Cap the speed if holding W and D simultaneously, for example
            lf_speed = max(min(lf_speed, SPEED_MAX), -SPEED_MAX)
            rb_speed = max(min(rb_speed, SPEED_MAX), -SPEED_MAX)

            # Read current positions
            lf_pos = get_motor_position(controller, servos, LEFT_FRONT_ID)
            rb_pos = get_motor_position(controller, servos, RIGHT_BACK_ID)

            # Update console text
            if 'w' in current_keys or 'a' in current_keys or 's' in current_keys or 'd' in current_keys:
                status = f"Moving: LF={lf_speed} RB={rb_speed}"
            else:
                status = "Idle"
                
            out_str = f"Status: {status} | Pos: [LF: {lf_pos}, RB: {rb_pos}]                    "
            print(out_str, end="\r")

            # Apply inversions if needed
            final_lf = -lf_speed if INVERT_LEFT else lf_speed
            final_rb = -rb_speed if INVERT_RIGHT else rb_speed
            
            # Only send serial commands if speed has changed to prevent flooding the serial bus
            if final_lf != last_lf_speed:
                set_motor_speed(controller, servos, LEFT_FRONT_ID, final_lf)
                last_lf_speed = final_lf
                
            if final_rb != last_rb_speed:
                set_motor_speed(controller, servos, RIGHT_BACK_ID, final_rb)
                last_rb_speed = final_rb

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
