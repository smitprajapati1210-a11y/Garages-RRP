import sys
import serial.tools.list_ports
import time

try:
    # Attempting to import from the most common library versions
    from python_st3215 import ST3215, ServoNotRespondingError
except ImportError:
    try:
        from st3215 import ST3215
        ServoNotRespondingError = Exception
    except ImportError:
        print("Please install the python-st3215 library first: pip install python-st3215")
        sys.exit(1)

def find_servo_port():
    print("Scanning for available serial ports...")
    ports = list(serial.tools.list_ports.comports())
    
    if not ports:
        print("No serial ports found. Please check your USB connections.")
        return None
        
    usb_ports = []
    for port in ports:
        if "USB" in port.description.upper() or "usb" in port.device.lower():
            usb_ports.append(port.device)
            
    if not usb_ports:
        return ports[0].device
        
    return usb_ports[0]

def scan_for_servo_ids(controller):
    print("\nScanning daisy chain for connected servos (checking IDs 1 to 30)...")
    
    found_ids = []
    
    # We scan 1 to 30 to catch multiple servos. If your IDs are higher, change the range to (1, 254)
    for test_id in range(1, 31):
        try:
            if hasattr(controller, 'wrap_servo'):
                servo = controller.wrap_servo(test_id)
                # Attempt to read something to test if it responds
                servo.sram.read_current_location()
                found_ids.append(test_id)
                print(f"--> Found servo with ID: {test_id}!")
                
        except ServoNotRespondingError:
            pass # Servo not at this ID, continue scanning
        except Exception:
            pass
            
    return found_ids

def main():
    port_name = find_servo_port()
    if not port_name:
        sys.exit(1)
        
    print(f"\nConnecting to ST3215 on port: {port_name} (Baudrate: 1,000,000)")
    
    try:
        controller = ST3215(port_name)
        
        # 1. Identify ALL servo IDs on the daisy chain
        found_ids = scan_for_servo_ids(controller)
        
        if not found_ids:
            print("\nCould not find any servos responding on IDs 1-30.")
            print("Please check that the battery power is on and the daisy chain is connected properly.")
            return
            
        print(f"\n======================================")
        print(f"Total servos found: {len(found_ids)}")
        print(f"Active IDs: {found_ids}")
        print(f"======================================")
        
        # 2. Ask user which ID they want to change
        target_input = input("\nWhich servo ID do you want to change? (Type the ID, or press Enter to exit): ").strip()
        
        if not target_input:
            print("Exiting...")
            return
            
        try:
            target_id = int(target_input)
            if target_id not in found_ids:
                print(f"Error: Servo ID {target_id} was not found on the bus. Exiting.")
                return
                
            # 3. Ask user for the NEW ID
            new_input = input(f"Enter a NEW ID for servo {target_id} (1-253): ").strip()
            if not new_input:
                print("Exiting...")
                return
                
            new_id = int(new_input)
            if 1 <= new_id <= 253:
                
                if new_id in found_ids and new_id != target_id:
                    print(f"WARNING: ID {new_id} is already taken by another servo on the chain!")
                    confirm = input("Are you sure you want to create an ID conflict? (y/n): ").strip().lower()
                    if confirm != 'y':
                        print("Canceling.")
                        return

                print(f"\nChanging servo ID from {target_id} to {new_id}...")
                
                if hasattr(controller, 'wrap_servo'):
                    servo = controller.wrap_servo(target_id)
                    
                    if hasattr(servo, 'eeprom') and hasattr(servo.eeprom, 'change_id'):
                        servo.eeprom.change_id(new_id)
                    elif hasattr(servo, 'eeprom') and hasattr(servo.eeprom, 'write_id'):
                        servo.eeprom.write_id(new_id)
                    elif hasattr(servo, 'change_id'):
                        servo.change_id(new_id)
                    else:
                        print("This specific library version's ID change method isn't recognized.")
                        
                elif hasattr(controller, 'ChangeId'):
                    controller.ChangeId(target_id, new_id)
                    
                print(f"\nSuccess! Changed ID {target_id} to {new_id}.")
                print("IMPORTANT: You must power off and power back on the servo (unplug battery) for the new ID to take effect!")
            else:
                print("Invalid ID. Must be between 1 and 253.")
                
        except ValueError:
            print("Invalid input. Please enter a valid number.")
        except Exception as e:
            print(f"\nFailed to change ID: {e}")
            
    except Exception as e:
        print(f"Error: {e}")
    finally:
        if 'controller' in locals() and hasattr(controller, 'close'):
            controller.close()

if __name__ == "__main__":
    main()
