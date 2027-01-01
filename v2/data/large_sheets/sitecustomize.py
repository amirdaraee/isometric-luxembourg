"""Python reads this at its start where neighbours.py puts its folder on the path. Three of the state's own sheets (the airport's
halls) are 16,384 pixels a side, more than Pillow opens by itself: its limit guards against files made to fill the memory."""
try:
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = 16384 * 16384
except ImportError:                                                 # (an environment without Pillow)
    pass
