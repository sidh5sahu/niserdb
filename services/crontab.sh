#!/bin/bash

# come to current directory
cd $(dirname $0)

TOPDIR=$(git rev-parse --show-toplevel)
CONFIG_FILE="cron_time.conf"

RESTART_COMMAND="systemctl --user stop flask-app.service && rm $TOPDIR/.secret_key && systemctl --user start flask-app.service"

# Verify if cron_time.conf exists
if [[ ! -f "$CONFIG_FILE" ]]; then
    echo "Error: $CONFIG_FILE not found"
    exit 1
fi

# Read and echo each line
while IFS= read -r line; do
    echo "$line $RESTART_COMMAND"
done < "$CONFIG_FILE"
