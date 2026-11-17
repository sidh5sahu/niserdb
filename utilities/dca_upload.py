"""Helpers to check DCA upload results from the log files written by the
RestHub-based CERN upload scripts.
"""

def is_success(logFile):
    """Report whether a DCA upload log records a successful response.

    The CERN upload writes the RestHub response into a log file; the
    literal ``"Response code: 200"`` appearing anywhere in it marks a
    successful upload. ``app.py`` uses this after each upload to decide
    whether to set the ``dca_upload_flag`` on the workflow row.

    Args:
        logFile: Path to the upload log file to scan.

    Returns:
        ``True`` if any line contains ``"Response code: 200"``;
        ``False`` when it does not, the file cannot be opened, or any
        other error occurs (the exception is swallowed).
    """
    try:
        # check whether Response code: 200 is written in the log file
        with open(logFile, "r") as file:
            for line in file:
                if "Response code: 200" in line:
                    return True

        return False
    except:
        return False
