"""Dew point calculation for the environmental conditions recorded with
assembly and QC steps.
"""

import math

def calculate_dew_point(temp_c, humidity):
    """
    Calculate dew point in °C using the Magnus-Tetens formula.

    Formula:
    Td = (b * alpha) / (a - alpha)
    alpha = (a * T) / (b + T) + ln(RH / 100)

    Args:
        temp_c: Air temperature in degrees Celsius.
        humidity: Relative humidity in percent (e.g. ``45`` for 45 %).

    Returns:
        Dew point in degrees Celsius, rounded to 2 decimal places.
        Returns the sentinel ``-999`` when the inputs are unusable (for
        example a non-numeric value passed through ``float`` conversion
        elsewhere, or ``humidity <= 0`` making ``log`` raise), so callers
        storing the value in ``dew_point`` columns get the sentinel as-is.
    """
    a = 17.27
    b = 237.7

    try:
        alpha = (a * temp_c) / (b + temp_c) + math.log(humidity / 100.0)
        dewpoint = (b * alpha) / (a - alpha)
        return round(dewpoint, 2)
    except Exception as e:
        return -999

if __name__ == "__main__":
    temp_c = float(input("Enter the temperature in °C: "))
    humidity = float(input("Enter the relative humidity in %: "))

    dewpoint = calculate_dew_point(temp_c, humidity)
    print(f"The dew point is {dewpoint} °C.")
