#!/bin/bash

# Exit immediately if a command exits with a non-zero status
set -e

# --- Configuration ---
SERVICE_NAME="flask-app.service"
SERVICE_FILE_NAME="${SERVICE_NAME}"
SERVICE_DIR="$HOME/.config/systemd/user"
SERVICE_FILE_PATH="${SERVICE_DIR}/${SERVICE_FILE_NAME}"

# --- Detection ---
CURRENT_USER=$(whoami)
PYTHON_PATH=$(which python3)
CURRENT_DIR=$(pwd)
APP_SCRIPT="app.py"

# --- Validation ---

# Check if python3 is found
if [ -z "$PYTHON_PATH" ]; then
    echo "Error: python3 not found in PATH."
    exit 1
fi

# Check if python3 path contains current working directory
if [[ ${PYTHON_PATH} =~ ${CURRENT_DIR} ]]; then
    :
else
    echo "Error: python3 path does not contain current working directory."
    exit 2
fi

# Check if app.py exists in current directory
if [ ! -f "${CURRENT_DIR}/${APP_SCRIPT}" ]; then
    echo "Error: '${APP_SCRIPT}' not found in current directory: ${CURRENT_DIR}"
    echo "Please run this script from the directory containing 'app.py'."
    exit 3
fi

# Check if systemd user instance is available
if ! systemctl --user status > /dev/null 2>&1; then
    echo "Warning: systemd --user does not appear to be running."
    echo "This script will create the file, but the service may not start automatically."
fi

# --- Preparation ---
# Create the systemd user directory if it doesn't exist
mkdir -pv "${SERVICE_DIR}"
mkdir -pv "${HOME}/.local/share/flask-app"

echo "Creating systemd user service file for user: ${CURRENT_USER}"
echo "Python Path: ${PYTHON_PATH}"
echo "Working Directory: ${CURRENT_DIR}"

# --- Generate Service File ---
cat > "${SERVICE_FILE_PATH}" <<EOF
[Unit]
Description=Flask App for ${CURRENT_USER}
After=network.target

[Service]
Type=simple
WorkingDirectory=${CURRENT_DIR}
ExecStartPre=/bin/sh -c "echo STARTING flask-app at \$(date) >> ${CURRENT_DIR}/logs/systemd.log.\$(date -I)"
ExecStart=/bin/bash -c "source ${CURRENT_DIR}/venv/bin/activate && \
    source ${CURRENT_DIR}/setup.sh && \
    exec >> ${CURRENT_DIR}/logs/systemd.log.\$(date -I) 2>> ${CURRENT_DIR}/logs/systemd.err.\$(date -I) && \
    ln -svrf ${CURRENT_DIR}/logs/systemd.log.\$(date -I) ${CURRENT_DIR}/logs/systemd.log && \
    ln -svrf ${CURRENT_DIR}/logs/systemd.err.\$(date -I) ${CURRENT_DIR}/logs/systemd.err && \
    env && \
    ${PYTHON_PATH} -u ${CURRENT_DIR}/app.py"
ExecStop=/bin/sh -c "echo STOPPING flask-app at \$(date) >> ${CURRENT_DIR}/logs/systemd.log.\$(date -I) && echo >> ${CURRENT_DIR}/logs/systemd.log.\$(date -I)"
Restart=always
RestartSec=5


[Install]
WantedBy=default.target
EOF

# --- Activation ---
echo "Reloading systemd user daemon..."
systemctl --user daemon-reload

echo "Enabling service (start at default.target)..."
systemctl --user is-enabled "${SERVICE_FILE_NAME}" || systemctl --user enable "${SERVICE_FILE_NAME}"

echo "Starting service..."
systemctl --user restart "${SERVICE_FILE_NAME}"

echo ""
echo "=== Success ==="
echo "Service file created at: ${SERVICE_FILE_PATH}"
echo "To check status: systemctl --user status ${SERVICE_FILE_NAME}"
echo "To view logs: tail -f ${CURRENT_DIR}/logs/systemd.log"
echo "To view errors: tail -f ${CURRENT_DIR}/logs/systemd.err"
