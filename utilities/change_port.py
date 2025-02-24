import json
import os
import re
import sys

def change_port():
    jsonFileName = "utilities/user_port.json"

    with open(jsonFileName) as f:
        data = json.load(f)

    mainFileName = "main.py"
    getUsername = os.popen("whoami").read().strip()
    port = data[getUsername]

    with open(mainFileName) as f:
        filedata = f.read()

    # search and replace app.run(host='0.0.0.0', port=*, debug=True), with username's port in main.py
    # file pattern using re and replace
    filedata = re.sub(r', port=\d+', ', port=' + str(port), filedata)

    with open(mainFileName, 'w') as f:
        f.write(filedata)

def main():
    change_port()

if __name__ == "__main__":
    main()
