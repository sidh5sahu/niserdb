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
