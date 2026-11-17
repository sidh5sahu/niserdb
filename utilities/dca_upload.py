"""Helpers to check DCA upload results from the log files written by the
RestHub-based CERN upload scripts.
"""

def is_success(logFile):
    try:
        # check whether Response code: 200 is written in the log file
        with open(logFile, "r") as file:
            for line in file:
                if "Response code: 200" in line:
                    return True

        return False
    except:
        return False
