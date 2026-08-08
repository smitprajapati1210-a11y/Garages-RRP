import sys
import time
import serial.tools.list_ports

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
    print("Scanning daisy chain for connected servos (checking IDs 1 to 30)...")
    found_ids = []
    
    for test_id in range(1, 31):
        try:
            if hasattr(controller, 'wrap_servo'):
                servo = controller.wrap_servo(test_id)
                # Test connection by reading position
                servo.sram.read_current_location()
                found_ids.append(test_id)
        except ServoNotRespondingError:
            pass 
        except Exception:
            pass
            
    return found_ids

def main():
    print("Looking for Servo Driver Board...")
    port_name = find_servo_port()
    
    if not port_name:
        print("Error: No serial ports found. Please check your USB connections.")
        sys.exit(1)
        
    print(f"Connecting to port: {port_name} (Baudrate: 1,000,000)")
    
    try:
        controller = ST3215(port_name)
        
        # Identify ALL connected motors
        active_ids = scan_for_servo_ids(controller)
        
        if not active_ids:
            print("\nCould not find any servos. Make sure they are powered and connected.")
            return
            
        print(f"\nSuccessfully found {len(active_ids)} motor(s) with IDs: {active_ids}")
        print("=====================================================")
        print("Reading real-time positions... (Press Ctrl+C to stop)")
        print("=====================================================")
        
        # If using the 'wrap_servo' API, we can wrap them once to make the loop faster
        servos = {}
        if hasattr(controller, 'wrap_servo'):
            for sid in active_ids:
                servos[sid] = controller.wrap_servo(sid)
        
        # Infinite loop to constantly read and print the position
        while True:
            output_string = ""
            
            for sid in active_ids:
                position = None
                
                try:
                    # Depending on which library version is installed
                    if servos:
                        # alessiodam's library version
                        position = servos[sid].sram.read_current_location()
                    elif hasattr(controller, 'ReadPos'):
                        # Mickael-Roger's library version
                        position = controller.ReadPos(sid)
                        
                    output_string += f"Motor {sid} Pos: {position}    |    "
                
                except Exception as e:
                    output_string += f"Motor {sid} Pos: ERROR    |    "
            
            # Print the positions (the end="\r" makes it overwrite the same line in the terminal so it looks clean)
            print(output_string, end="\r")
            
            # A tiny delay so we don't overwhelm the serial bus
            time.sleep(0.05)
            
    except KeyboardInterrupt:
        print("\n\nStopped by user (Ctrl+C). Exiting gracefully...")
    except Exception as e:
        print(f"\nError: {e}")
    finally:
        if 'controller' in locals() and hasattr(controller, 'close'):
            controller.close()

if __name__ == "__main__":
    main()
