# Hold both active-high outputs low even during recovery and slot verification.
from machine import Pin
_low = Pin(11, Pin.OUT, value=0)
_high = Pin(0, Pin.OUT, value=0)
